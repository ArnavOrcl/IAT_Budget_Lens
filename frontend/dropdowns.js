/* Rounded select menus; native selects remain the source of application state. */
(() => {
  const menus = [];
  document.querySelectorAll('select').forEach(select => {
    const wrapper = document.createElement('div');
    wrapper.className = 'rounded-select';
    select.before(wrapper);
    wrapper.append(select);
    select.classList.add('rounded-select-source');
    select.tabIndex = -1;
    select.setAttribute('aria-hidden', 'true');

    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.id = select.id + '-trigger';
    trigger.className = 'rounded-select-trigger';
    trigger.setAttribute('aria-haspopup', 'listbox');
    trigger.setAttribute('aria-expanded', 'false');
    const value = document.createElement('span');
    value.id = select.id + '-display';
    const arrow = document.createElement('span');
    arrow.className = 'rounded-select-arrow';
    arrow.setAttribute('aria-hidden', 'true');
    trigger.append(value, arrow);

    const list = document.createElement('div');
    list.id = select.id + '-menu';
    list.className = 'rounded-select-menu';
    list.setAttribute('role', 'listbox');
    list.hidden = true;
    trigger.setAttribute('aria-controls', list.id);
    const label = [...document.querySelectorAll('label')].find(item => item.htmlFor === select.id);
    if (label) {
      label.id ||= select.id + '-label';
      label.htmlFor = trigger.id;
      trigger.setAttribute('aria-labelledby', label.id + ' ' + value.id);
      list.setAttribute('aria-labelledby', label.id);
    } else {
      trigger.setAttribute('aria-label', select.getAttribute('aria-label') || select.id);
      list.setAttribute('aria-label', select.getAttribute('aria-label') || select.id);
    }
    wrapper.append(trigger, list);

    const items = () => [...list.children].filter(item => item.getAttribute('aria-disabled') !== 'true');
    function close(restoreFocus = false) {
      list.hidden = true;
      trigger.setAttribute('aria-expanded', 'false');
      wrapper.classList.remove('is-open');
      if (restoreFocus) trigger.focus({preventScroll: true});
    }
    function focusItem(index) {
      const options = items();
      if (!options.length) return;
      const target = options[(index + options.length) % options.length];
      target.focus({preventScroll: true});
      target.scrollIntoView({block: 'nearest', inline: 'nearest'});
    }
    function open() {
      if (trigger.disabled) return;
      menus.forEach(menu => menu.close());
      list.hidden = false;
      wrapper.classList.add('is-open');
      trigger.setAttribute('aria-expanded', 'true');
      const bounds = trigger.getBoundingClientRect();
      wrapper.classList.toggle('opens-up', innerHeight - bounds.bottom < Math.min(list.scrollHeight, 280) && bounds.top > innerHeight - bounds.bottom);
      const selected = items().findIndex(item => item.getAttribute('aria-selected') === 'true');
      focusItem(Math.max(0, selected));
    }
    function sync() {
      value.textContent = select.selectedOptions[0]?.textContent || 'Choose an option';
      trigger.disabled = select.disabled || !select.options.length;
      list.replaceChildren();
      [...select.options].forEach(option => {
        const item = document.createElement('div');
        item.className = 'rounded-select-option';
        item.setAttribute('role', 'option');
        item.setAttribute('aria-selected', String(option.selected));
        item.setAttribute('aria-disabled', String(option.disabled));
        item.tabIndex = -1;
        const text = document.createElement('span');
        text.textContent = option.textContent;
        const check = document.createElement('span');
        check.className = 'rounded-select-check';
        check.textContent = option.selected ? '✓' : '';
        check.setAttribute('aria-hidden', 'true');
        item.append(text, check);
        item.addEventListener('click', () => {
          if (option.disabled) return;
          const changed = select.value !== option.value;
          select.value = option.value;
          close(true);
          if (changed) select.dispatchEvent(new Event('change', {bubbles: true}));
          sync();
        });
        list.append(item);
      });
      if (trigger.disabled) close();
    }
    trigger.addEventListener('click', () => list.hidden ? open() : close());
    trigger.addEventListener('keydown', event => {
      if (['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) {
        event.preventDefault();
        open();
        if (event.key === 'Home') focusItem(0);
        if (event.key === 'End') focusItem(items().length - 1);
      }
    });
    list.addEventListener('keydown', event => {
      const options = items(), index = options.indexOf(document.activeElement);
      if (['ArrowDown', 'ArrowUp', 'Home', 'End', 'Escape', 'Enter', ' '].includes(event.key)) event.preventDefault();
      if (event.key === 'ArrowDown') focusItem(index + 1);
      else if (event.key === 'ArrowUp') focusItem(index - 1);
      else if (event.key === 'Home') focusItem(0);
      else if (event.key === 'End') focusItem(options.length - 1);
      else if (event.key === 'Escape') close(true);
      else if (event.key === 'Enter' || event.key === ' ') options[index]?.click();
      else if (event.key === 'Tab') close();
      else if (event.key.length === 1) {
        const match = options.findIndex((item, position) => position > index && item.textContent.toLowerCase().startsWith(event.key.toLowerCase()));
        const fallback = options.findIndex(item => item.textContent.toLowerCase().startsWith(event.key.toLowerCase()));
        if (match >= 0 || fallback >= 0) focusItem(match >= 0 ? match : fallback);
      }
    });
    wrapper.addEventListener('focusout', event => {
      if (!wrapper.contains(event.relatedTarget)) close();
    });
    select.addEventListener('change', sync);
    new MutationObserver(sync).observe(select, {childList: true, subtree: true, attributes: true, characterData: true});
    menus.push({wrapper, close});
    sync();
  });
  document.addEventListener('pointerdown', event => menus.forEach(menu => {
    if (!menu.wrapper.contains(event.target)) menu.close();
  }));
  window.addEventListener('popstate', () => menus.forEach(menu => menu.close()));
})();
