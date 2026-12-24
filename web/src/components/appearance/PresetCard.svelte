<script>
  import { colors, fontStack, secondGlow } from "../../lib/theme/options.js";
  import Icon from "../Icon.svelte";

  /** A small drawing of the app in the colours, shapes and layout of a theme. */
  let { name, theme, active = false, onuse, onmore = null } = $props();

  const c = $derived(colors(theme));
  const art = $derived(theme.covers === "circle" ? "50%" : theme.covers === "square" ? "0" : `${Math.min(6, theme.round / 2)}px`);
  const button = $derived(theme.controls === "round" ? "50%" : theme.controls === "square" ? "0" : round);
  const second = $derived(secondGlow(theme, c.dark));
  const round = $derived(`${Math.min(8, theme.round / 1.6)}px`);
</script>

<div class={["card", { active }]}>
  <button class="use" aria-pressed={active} onclick={onuse}>
    <span
      class={["mini", { right: theme.sidebar === "right", top: theme.player === "top", floating: theme.playerFloating }]}
      style:background={c.chrome}
      style:--side={theme.sidebarIcons ? "11px" : "34px"}
      aria-hidden="true"
    >
      <span class="nav">
        {#each [0, 1, 2, 3] as i (i)}<i style:background={i ? c.text3 : c.accent} style:border-radius={round}></i>{/each}
      </span>
      <span class="page" style:background="{second ? `radial-gradient(90% 90% at 100% 0, ${second}, transparent), ` : ""}linear-gradient({theme.glow ? `color-mix(in oklab, ${c.glow} ${Math.min(100, theme.glow / 1.6)}%, ${c.stage})` : c.stage}, {c.stage} 75%)" style:border-radius={round}>
        <b style:font-family={fontStack(theme.titleFont || theme.font)} style:color={c.text} style:font-weight={theme.titleWeight} style:text-transform={theme.titleCase === "upper" ? "uppercase" : null}>Aa</b>
        <span class="covers">
          {#each [c.accent, c.glow, c.raised] as colour, i (i)}<i style:background={colour} style:border-radius={art}></i>{/each}
        </span>
      </span>
      <span class="bar" style:background={theme.playerFloating ? c.raised : null} style:border-radius={round}>
        <i style:background={c.text3}></i><i class="play" style:background={c.accent} style:border-radius={button}></i><i style:background={c.text3}></i>
      </span>
    </span>
    <span class="name clip">{name}{#if active}<Icon name="check" size={14} />{/if}</span>
  </button>
  {#if onmore}<button class="icon-btn more" aria-label="More for {name}" onclick={(event) => onmore(event.currentTarget)}><Icon name="dots-three" size={18} /></button>{/if}
</div>

<style>
  .card {
    position: relative;
  }
  .use {
    display: block;
    width: 100%;
    text-align: left;
  }
  .mini {
    display: grid;
    grid-template: "side page" 1fr "bar bar" 20px / var(--side) 1fr;
    aspect-ratio: 16 / 10;
    overflow: hidden;
    border-radius: 8px;
    box-shadow: 0 0 0 1px var(--line-2);
    transition: box-shadow var(--fast);
  }
  .use:hover .mini {
    box-shadow: 0 0 0 1px rgb(from var(--ink) r g b / 0.4);
  }
  .active .mini,
  .active .use:hover .mini {
    box-shadow: 0 0 0 2px var(--accent);
  }
  .mini.right {
    grid-template: "page side" 1fr "bar bar" 20px / 1fr var(--side);
  }
  .mini.top {
    grid-template: "bar bar" 20px "side page" 1fr / var(--side) 1fr;
  }
  .mini.top.right {
    grid-template: "bar bar" 20px "page side" 1fr / 1fr var(--side);
  }
  .nav {
    grid-area: side;
    display: grid;
    align-content: start;
    gap: 5px;
    padding: 9px 3px 0 5px;
  }
  .nav i {
    height: 3px;
    opacity: 0.8;
  }
  .page {
    grid-area: page;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    min-width: 0;
    padding: 6px 8px 8px;
  }
  .page b {
    font-size: 17px;
    line-height: 1.2;
  }
  .covers {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    max-width: 90px;
  }
  .covers i {
    aspect-ratio: 1;
  }
  .bar {
    grid-area: bar;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 5px;
  }
  .floating .bar {
    margin: 2px 6px 4px;
  }
  .bar i {
    width: 18px;
    height: 2px;
  }
  .bar .play {
    width: 10px;
    height: 10px;
  }
  .name {
    display: flex;
    align-items: center;
    gap: 6px;
    height: 32px;
    padding-right: 34px;
    font-weight: 570;
  }
  .more {
    position: absolute;
    right: 0;
    bottom: 0;
  }
</style>
