<script>
  import { closeMenu, ui } from "../lib/ui.svelte.js";
  import Icon from "./Icon.svelte";

  let root = $state();
  let place = $state({ left: 0, top: 0 });
  let open = $state(-1); // index of the item whose submenu is shown
  let sub = $state({ left: 0, top: 0 });
  let timer;

  const MARGIN = 8;

  $effect(() => {
    const menu = ui.menu;
    if (!menu || !root) return;
    open = -1;
    const { offsetWidth: w, offsetHeight: h } = root;
    place = {
      left: Math.max(MARGIN, Math.min(menu.x, innerWidth - w - MARGIN)),
      top: Math.max(MARGIN, menu.y + h > innerHeight - MARGIN ? menu.y - h : menu.y),
    };
    root.focus({ preventScroll: true });
  });

  function showSub(index, node) {
    clearTimeout(timer);
    open = index;
    requestAnimationFrame(() => {
      const panel = root?.querySelector(".submenu");
      if (!panel) return;
      const row = node.getBoundingClientRect();
      const fitsRight = row.right + panel.offsetWidth + MARGIN < innerWidth;
      sub = {
        left: fitsRight ? row.right - 2 : row.left - panel.offsetWidth + 2,
        top: Math.max(MARGIN, Math.min(row.top - 5, innerHeight - panel.offsetHeight - MARGIN)),
      };
    });
  }

  function enter(item, index, event) {
    clearTimeout(timer);
    const node = event.currentTarget;
    if (item.items) timer = setTimeout(() => showSub(index, node), 90);
    else timer = setTimeout(() => (open = -1), 160);
  }

  function run(item, index, event) {
    if (item.disabled) return;
    if (item.items) return showSub(index, event.currentTarget);
    closeMenu();
    item.action?.();
  }

  function key(event) {
    const scope = event.target.closest(".submenu") ?? root;
    const items = [...scope.querySelectorAll(":scope > button:not(:disabled)")];
    const at = items.indexOf(document.activeElement);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      const next = event.key === "ArrowDown" ? at + 1 : at < 0 ? items.length - 1 : at - 1;
      items[(next + items.length) % items.length]?.focus();
    } else if (event.key === "ArrowRight" && document.activeElement?.dataset.sub) {
      document.activeElement.click();
      setTimeout(() => root?.querySelector(".submenu button")?.focus(), 40);
    } else if (event.key === "ArrowLeft" && scope !== root) {
      const parent = root.querySelectorAll(":scope > button")[0];
      root.querySelector(`[data-index="${open}"]`)?.focus() ?? parent?.focus();
      open = -1;
    } else if (event.key === "Tab") closeMenu();
    else return;
    event.preventDefault();
    event.stopPropagation();
  }
</script>

{#snippet entry(item, index, nested)}
  {#if item === "separator"}
    <hr />
  {:else}
    <button
      role="menuitem"
      class={{ danger: item.danger, open: !nested && open === index }}
      disabled={item.disabled}
      data-index={nested ? null : index}
      data-sub={item.items ? "yes" : null}
      onpointerenter={nested ? null : (event) => enter(item, index, event)}
      onclick={(event) => run(item, index, event)}
    >
      {#if item.icon}<Icon name={item.icon} size={16} fill={item.icon === "play"} />{/if}
      <span class="clip">{item.label}</span>
      {#if item.checked}<Icon name="check" size={14} />{/if}
      {#if item.items}<span class="caret"><Icon name="caret-right" size={12} /></span>{/if}
    </button>
  {/if}
{/snippet}

{#if ui.menu}
  <!-- svelte-ignore a11y_no_static_element_interactions -->
  <div
    class="backdrop"
    onpointerdown={closeMenu}
    oncontextmenu={(event) => {
      event.preventDefault();
      closeMenu();
    }}
  ></div>
  {#key ui.menu}
    <div
      class="menu"
      role="menu"
      tabindex="-1"
      bind:this={root}
      style:left="{place.left}px"
      style:top="{place.top}px"
      onkeydown={key}
    >
      {#each ui.menu.items as item, index (index)}{@render entry(item, index, false)}{/each}
      {#if open >= 0 && ui.menu.items[open]?.items}
        <div
          class="menu submenu"
          role="menu"
          tabindex="-1"
          style:left="{sub.left}px"
          style:top="{sub.top}px"
          onpointerenter={() => clearTimeout(timer)}
        >
          {#each ui.menu.items[open].items as item, index (index)}{@render entry(item, index, true)}{/each}
        </div>
      {/if}
    </div>
  {/key}
{/if}

<style>
  .backdrop {
    position: fixed;
    inset: 0;
    z-index: 60;
  }
  .menu {
    position: fixed;
    z-index: 61;
    min-width: 204px;
    max-width: 280px;
    padding: 5px;
    border-radius: var(--r-x);
    background: var(--raised);
    box-shadow:
      0 0 0 1px var(--line-2),
      0 14px 40px rgb(0 0 0 / calc(0.5 * var(--drop)));
    animation: open 130ms var(--ease);
    transform-origin: top left;
  }
  .submenu {
    max-height: min(420px, calc(100vh - 32px));
    overflow-y: auto;
  }
  @keyframes open {
    from {
      opacity: 0;
      transform: scale(0.97);
    }
  }
  .menu:focus {
    outline: none;
  }
  button {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    height: 31px;
    padding: 0 9px;
    border-radius: var(--r-i);
    text-align: left;
    color: var(--text);
  }
  button :global(svg) {
    color: var(--text-2);
  }
  button span {
    flex: 1;
  }
  .caret {
    flex: none;
  }
  button:hover:not(:disabled),
  button:focus-visible,
  button.open {
    background: var(--press);
    outline: none;
  }
  .danger,
  .danger :global(svg) {
    color: var(--danger);
  }
  hr {
    height: 1px;
    margin: 5px 9px;
    border: 0;
    background: var(--line);
  }
</style>
