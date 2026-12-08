import json
from threading import RLock
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict, model_validator
from langchain.tools import ToolRuntime
from iat_agent.lambdas.lambda_type import LambdaFunction
from retrieval_pipeline.investigation import query_spending, compare_periods, inspect_transactions
from retrieval_pipeline.optimization import simulate_budget
from retrieval_pipeline.goal import evaluate_goal

Category=Literal['','Housing','Groceries','Dining','Transport','Shopping','Subscriptions']


class InvestigationInput(BaseModel):
    """Keep strict user inputs while accepting SDK-only runtime injection."""
    model_config=ConfigDict(extra='forbid')

    @model_validator(mode='before')
    @classmethod
    def strip_sdk_runtime(cls,value):
        if isinstance(value,dict) and isinstance(value.get('runtime'),ToolRuntime):
            return {key:item for key,item in value.items() if key!='runtime'}
        return value


class QueryInput(InvestigationInput):
    category: Category = ''
    group_by: Literal['category','merchant','week'] = 'merchant'
    merchant: str = Field(default='',max_length=60)
    min_amount_paise: int = Field(default=0,ge=0)


class CompareInput(InvestigationInput):
    category: Category = ''
    baseline_month: str = Field(default='',pattern=r'^$|^2026-(06|07|08|09|10|11)$')
    merchant: str = Field(default='',max_length=60)


class InspectInput(InvestigationInput):
    transaction_ids: list[str] = Field(default_factory=list,max_length=8)
    category: Category = ''
    merchant: str = Field(default='',max_length=60)
    order: Literal['largest','latest'] = 'largest'
    limit: int = Field(default=5,ge=1,le=8)


class BudgetCut(BaseModel):
    model_config = ConfigDict(extra='forbid')
    option_id: str = Field(pattern=r'^C[1-9][0-9]?$')
    count: int = Field(ge=1, le=28, strict=True)


class SimulateBudgetInput(InvestigationInput):
    cuts: list[BudgetCut] = Field(min_length=1, max_length=10)


class EvaluateGoalInput(InvestigationInput):
    cuts: list[BudgetCut] = Field(max_length=10)


SCHEMAS={'query_spending':QueryInput,'compare_periods':CompareInput,'inspect_transactions':InspectInput}
FUNCTIONS={'query_spending':query_spending,'compare_periods':compare_periods,'inspect_transactions':inspect_transactions}


class InvestigationSession:
    """Per-request receipts, deduplication and a bounded execution budget."""
    def __init__(self,month,on_event=None,*,attempt_limit=3):
        self.month=month
        self.receipts=[]
        self.cache={}
        self.lock=RLock()
        self.attempt_limit=attempt_limit
        self.on_event=on_event or (lambda *args,**kwargs:None)

    def execute(self,name,arguments):
        with self.lock:
            key=name+json.dumps(arguments,sort_keys=True)
            if key in self.cache:
                return json.dumps(dict(status='DUPLICATE',receipt_id=self.cache[key],note='Already executed; use its earlier result.'))
            if len(self.receipts)>=self.attempt_limit:
                return json.dumps(dict(status='LIMIT_REACHED',note='Tool attempt limit reached. Return DONE.'))
            self.on_event(name,'started',attempt=len(self.receipts)+1)
            try:
                result=self.run_tool(name,arguments)
            except (ValueError,TypeError) as exc:
                result=dict(status='ERROR',message=str(exc))
            receipt=dict(receipt_id='R'+str(len(self.receipts)+1),tool=name,result=result)
            self.cache[key]=receipt['receipt_id']
            self.receipts.append(receipt)
            self.on_event(name,'error' if result.get('status')=='ERROR' else 'completed',receipt=receipt)
            return json.dumps(self.model_receipt(receipt),separators=(',',':'))

    def model_receipt(self, receipt):
        return receipt

    def run_tool(self,name,arguments):
        validated=SCHEMAS[name](**arguments).model_dump()
        return FUNCTIONS[name](self.month,**validated)


class OptimizationSession(InvestigationSession):
    def __init__(self, report, choices, protected_categories, on_event, *, attempt_limit):
        super().__init__(report['month'], on_event, attempt_limit=attempt_limit)
        self.report = report
        self.choices = choices
        self.protected_categories = protected_categories

    def run_tool(self, name, arguments):
        if name == 'simulate_budget':
            validated = SimulateBudgetInput(**arguments).model_dump()
            return simulate_budget(self.report, self.choices, **validated,
                                   protected_categories=self.protected_categories)
        return super().run_tool(name, arguments)

    def model_receipt(self, receipt):
        if receipt['result']['status'] != 'SIMULATED':
            return receipt
        # The prompt already has category history. Keep full details in the stream.
        return {**receipt, 'result': {k: v for k, v in receipt['result'].items() if k != 'categories'}}


class SimulateBudget(LambdaFunction):
    def __call__(self, cuts: list[BudgetCut]) -> str:
        return self.config.execute('simulate_budget', {
            'cuts': sorted((BudgetCut.model_validate(cut).model_dump() for cut in cuts),
                           key=lambda cut: cut['option_id']),
        })


class GoalSession(InvestigationSession):
    def __init__(self, month, goal, options, on_event, *, attempt_limit):
        super().__init__(month, on_event, attempt_limit=attempt_limit)
        self.goal = goal
        self.options = options

    def run_tool(self, name, arguments):
        if name == 'evaluate_goal':
            validated = EvaluateGoalInput(**arguments).model_dump()
            return evaluate_goal(self.goal, self.options, **validated)
        return super().run_tool(name, arguments)

    def model_receipt(self, receipt):
        if receipt['result']['status'] != 'GOAL_EVALUATED':
            return receipt
        return {**receipt, 'result': {k: v for k, v in receipt['result'].items() if k != 'roadmap'}}


class EvaluateGoal(LambdaFunction):
    def __call__(self, cuts: list[BudgetCut]) -> str:
        return self.config.execute('evaluate_goal', {
            'cuts': sorted((BudgetCut.model_validate(cut).model_dump() for cut in cuts),
                           key=lambda cut: cut['option_id']),
        })


class QuerySpending(LambdaFunction):
    def __call__(self,category: str='',group_by: str='merchant',merchant: str='',min_amount_paise: int=0) -> str:
        return self.config.execute('query_spending',dict(category=category,group_by=group_by,merchant=merchant,min_amount_paise=min_amount_paise))


class ComparePeriods(LambdaFunction):
    def __call__(self,category: str='',baseline_month: str='',merchant: str='') -> str:
        return self.config.execute('compare_periods',dict(category=category,baseline_month=baseline_month,merchant=merchant))


class InspectTransactions(LambdaFunction):
    def __call__(self,transaction_ids: list[str] | None=None,category: str='',merchant: str='',order: str='largest',limit: int=5) -> str:
        return self.config.execute('inspect_transactions',dict(transaction_ids=transaction_ids or [],category=category,merchant=merchant,order=order,limit=limit))
