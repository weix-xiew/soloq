<script>
  import { playlists } from "../../lib/playlists.svelte.js";
  import { settings } from "../../lib/settings.svelte.js";
  import {
    addCode, change, copyCode, deletePreset, isStandard, look, removePicture, renamePreset, resetLook, savePreset, setPicture,
    surpriseMe, updatePreset, usePreset,
  } from "../../lib/theme.svelte.js";
  import { withPreset } from "../../lib/theme/options.js";
  import { PRESETS } from "../../lib/theme/presets.js";
  import { askText, openMenu, toast } from "../../lib/ui.svelte.js";
  import Icon from "../Icon.svelte";
  import Choice from "./Choice.svelte";
  import Colour from "./Colour.svelte";
  import Font from "./Font.svelte";
  import Order from "./Order.svelte";
  import PresetCard from "./PresetCard.svelte";
  import Range from "./Range.svelte";
  import Several from "./Several.svelte";
  import Toggle from "./Toggle.svelte";

  const NAV_NAMES = { home: "Home", search: "Search", library: "Your Library", liked: "Liked Songs", downloads: "Downloads" };
  const HOME_NAMES = {
    hero: "Current song", recent: "Recently played", top: "Most played", artists: "Favourite artists", added: "Recently added",
    recommended: "Recommended for you",
  };
  const COLUMN_NAMES = { cover: "Cover", album: "Album", added: "Date added", plays: "Plays", time: "Length" };
  const BUTTON_NAMES = { shuffle: "Shuffle", repeat: "Repeat", like: "Like", lyrics: "Lyrics", queue: "Queue", volume: "Volume", fullscreen: "Full screen" };

  const theme = $derived(look.theme);
  const set = (name) => (value) => change({ [name]: value });
  let file;

  async function saveAs() {
    const name = await askText({ title: "Save this look", placeholder: "Name", confirm: "Save" });
    if (name && (await savePreset(name))) toast(`${name} saved`);
  }
  async function paste() {
    const code = await askText({ title: "Use a friend's look", placeholder: "Paste the code", confirm: "Use" });
    if (code && !(await addCode(code))) toast("This isn't a SoloQ look. Copy the whole code and try again.", { kind: "error" });
  }
  async function rename(preset) {
    const name = await askText({ title: "Rename look", value: preset.name, confirm: "Rename" });
    if (name) renamePreset(preset.id, name);
  }
  const more = (preset) => (element) =>
    openMenu(element, [
      { label: "Rename", icon: "pencil-simple", action: () => rename(preset) },
      { label: "Replace with the current look", icon: "arrow-clockwise", action: () => updatePreset(preset.id) },
      { label: "Copy code for a friend", icon: "link", action: () => copyCode(preset.name, preset.theme) },
      "separator",
      { label: "Delete", icon: "trash", danger: true, action: () => deletePreset(preset.id) },
    ]);
  const currentName = $derived([...look.mine, ...PRESETS].find((preset) => preset.id === look.active)?.name ?? "My look");
</script>

<section>
  <h2 class="heading">Presets</h2>
  <p class="quiet">Pick one, then change anything below. Your menu, Home and window size stay as you set them.</p>
  <div class="presets">
    {#each PRESETS as preset (preset.id)}
      <PresetCard name={preset.name} theme={withPreset(theme, preset)} active={look.active === preset.id} onuse={() => usePreset(preset)} />
    {/each}
    {#each look.mine as preset (preset.id)}
      <PresetCard name={preset.name} theme={preset.theme} active={look.active === preset.id} onuse={() => usePreset(preset)} onmore={more(preset)} />
    {/each}
  </div>
  <div class="actions">
    <button class="btn primary" onclick={saveAs}>Save this look</button>
    <button class="btn" onclick={surpriseMe}><Icon name="sparkle" size={16} /> Surprise me</button>
    <button class="btn" onclick={() => copyCode(currentName)}>Copy code for a friend</button>
    <button class="btn" onclick={paste}>Paste a code</button>
    <button class="btn plain" disabled={isStandard()} onclick={resetLook}>Reset everything</button>
  </div>
</section>

<section>
  <h2 class="heading">Colours</h2>
  {#if theme.background === "auto"}
    <Choice title="Brightness" options={[["dark", "Dark"], ["light", "Light"]]} value={theme.scheme} onselect={set("scheme")} />
  {/if}
  <Colour title="Accent" note="Buttons, the current song and the glow." word="cover" automatic="From the cover" value={theme.accent} current={look.colors.accent} onselect={set("accent")} />
  <Colour title="Background" word="auto" automatic="Automatic" value={theme.background} current={look.colors.chrome} onselect={set("background")} />
  <Colour title="Text" note="Made lighter or darker when it would be hard to read." word="auto" automatic="Automatic" value={theme.text} current={look.colors.text} onselect={set("text")} />
  <Range title="Contrast of quieter text" value={theme.contrast} onselect={set("contrast")} />
  <Range title="Tint of the surfaces" note="How much of the cover's colour the background takes on." value={theme.tinted} max={300} step={5} onselect={set("tinted")} />
  <Range title="Difference between surfaces" value={theme.depth} max={200} step={5} onselect={set("depth")} />
  <Range title="Glow" value={theme.glow} max={200} step={5} onselect={set("glow")} />
  <Colour title="Second light" note="Another colour that shines in from the other side." word="auto" automatic="None" value={theme.accent2} current={theme.accent2 === "auto" ? look.colors.accent : theme.accent2} onselect={set("accent2")} />
  <Range title="Thin lines" value={theme.borders} max={300} step={10} onselect={set("borders")} />
</section>

<section>
  <h2 class="heading">Background</h2>
  <Choice title="Pattern" options={[["none", "None"], ["dots", "Dots"], ["grid", "Grid"], ["lines", "Lines"], ["grain", "Grain"]]} value={theme.pattern} onselect={set("pattern")} />
  {#if theme.pattern !== "none"}<Range title="Strength of the pattern" value={theme.patternStrength} min={5} onselect={set("patternStrength")} />{/if}
  <Choice
    title="Picture"
    options={[["none", "None"], ["cover", "Cover of the song"], ["picture", "My picture"]]}
    value={theme.wallpaper}
    onselect={(value) => (value === "picture" && !look.picture ? file.click() : change({ wallpaper: value }))}
  />
  <input
    bind:this={file}
    type="file"
    accept="image/jpeg,image/png,image/webp"
    hidden
    onchange={(event) => {
      const [chosen] = event.currentTarget.files;
      event.currentTarget.value = "";
      if (chosen) setPicture(chosen);
    }}
  />
  {#if look.picture}
    <div class="setting">
      <div class="own"><img src={look.picture} alt="" /><h3>My picture</h3></div>
      <div class="actions">
        <button class="btn" onclick={() => file.click()}>Choose another</button>
        <button class="btn plain" onclick={removePicture}>Remove</button>
      </div>
    </div>
  {/if}
  {#if theme.wallpaper !== "none"}
    <Range title="Blur" value={theme.wallBlur} unit="px" onselect={set("wallBlur")} />
    <Range title="Dimming" note="More makes text easier to read." value={theme.wallDim} min={20} max={95} onselect={set("wallDim")} />
  {/if}
</section>

<section>
  <h2 class="heading">Shapes and text</h2>
  <Range title="Rounded corners" value={theme.round} max={20} unit="px" onselect={set("round")} />
  <Choice title="Covers" options={[["rounded", "Rounded"], ["square", "Square"], ["circle", "Circle"]]} value={theme.covers} onselect={set("covers")} />
  <Choice title="Buttons" options={[["soft", "Like the corners"], ["round", "Round"], ["square", "Square"]]} value={theme.controls} onselect={set("controls")} />
  <Choice title="Cards" options={[["plain", "Plain"], ["framed", "Framed"], ["raised", "Raised"]]} value={theme.cardStyle} onselect={set("cardStyle")} />
  <Range title="Thickness of sliders" value={theme.barSize} min={2} max={10} unit="px" onselect={set("barSize")} />
  <Font title="Font" value={theme.font} onselect={set("font")} />
  <Font title="Font of headings" value={theme.titleFont} same="Same as the text" onselect={set("titleFont")} />
  <Range title="Size of headings" value={theme.titleSize} min={70} max={140} onselect={set("titleSize")} />
  <Range title="Weight of headings" value={theme.titleWeight} min={300} max={800} step={10} unit="" onselect={set("titleWeight")} />
  <Toggle title="Headings in capitals" value={theme.titleCase === "upper"} onselect={(on) => change({ titleCase: on ? "upper" : "none" })} />
  {#if settings.info?.desktop}
    <Range title="Size of everything" value={theme.zoom} min={80} max={130} step={5} live={false} onselect={set("zoom")} />
  {/if}
</section>

<section>
  <h2 class="heading">Layout</h2>
  <Choice title="Spacing" options={[["compact", "Compact"], ["normal", "Normal"], ["roomy", "Roomy"]]} value={theme.density} onselect={set("density")} />
  <Range title="Size of cards" value={theme.cards} min={110} max={260} unit="px" onselect={set("cards")} />
  <Choice title="Sidebar" options={[["left", "Left"], ["right", "Right"]]} value={theme.sidebar} onselect={set("sidebar")} />
  <Toggle title="Sidebar with icons only" value={theme.sidebarIcons} onselect={set("sidebarIcons")} />
  {#if !theme.sidebarIcons}
    <Range title="Width of the sidebar" value={theme.sidebarWidth} min={190} max={340} unit="px" onselect={set("sidebarWidth")} />
  {/if}
  <Toggle title="Playlists in the sidebar" value={theme.sidebarPlaylists} onselect={set("sidebarPlaylists")} />
  <Order title="Menu" note="Settings always stays, so you can find your way back." names={NAV_NAMES} order={theme.nav} hidden={theme.navHidden} onorder={set("nav")} onhide={set("navHidden")} />
  <Choice title="Player" options={[["bottom", "Bottom"], ["top", "Top"]]} value={theme.player} onselect={set("player")} />
  <Toggle title="Floating player" value={theme.playerFloating} onselect={set("playerFloating")} />
  <Toggle title="Cover in the player turns like a record" value={theme.barCover === "record"} onselect={(on) => change({ barCover: on ? "record" : "still" })} />
  <Several title="Buttons in the player" names={BUTTON_NAMES} value={theme.buttons} onselect={set("buttons")} />
</section>

<section>
  <h2 class="heading">Pages</h2>
  <div class="setting">
    <div><h3 id="start-page">Open SoloQ on</h3></div>
    <select class="field start" aria-labelledby="start-page" value={theme.start} onchange={(event) => change({ start: event.currentTarget.value })}>
      {#each Object.entries(NAV_NAMES) as [id, label] (id)}<option value={id}>{label}</option>{/each}
      {#each playlists.list as playlist (playlist.id)}<option value="playlist:{playlist.id}">{playlist.name}</option>{/each}
    </select>
  </div>
  <Order title="Home" names={HOME_NAMES} order={theme.home} hidden={theme.homeHidden} onorder={set("home")} onhide={set("homeHidden")} />
  <Several title="Columns in song lists" names={COLUMN_NAMES} value={theme.columns} onselect={set("columns")} />
  <Toggle title="Lines between songs" value={theme.rowLines} onselect={set("rowLines")} />
  <Toggle title="Singles among the albums" value={theme.singles} onselect={set("singles")} />
</section>

<section>
  <h2 class="heading">Page of the song</h2>
  <p class="quiet">Click the song in the player to open it.</p>
  <Choice title="Style" options={[["classic", "Classic"], ["centred", "Centred"], ["record", "Record"], ["poster", "Poster"]]} value={theme.nowPlaying} onselect={set("nowPlaying")} />
  <Choice title="Background" options={[["cover", "Blurred cover"], ["colour", "Colour"], ["aurora", "Moving lights"], ["plain", "Plain"]]} value={theme.nowBackdrop} onselect={set("nowBackdrop")} />
  {#if theme.nowPlaying === "classic" || theme.nowPlaying === "centred"}<Toggle title="Cover turns like a record" value={theme.nowSpin} onselect={set("nowSpin")} />{/if}
  {#if theme.nowPlaying === "record" || theme.barCover === "record" || (theme.nowSpin && theme.nowPlaying !== "poster")}<Range title="One turn takes" value={theme.spinSeconds} min={4} max={60} unit="s" onselect={set("spinSeconds")} />{/if}
  {#if theme.nowPlaying !== "poster"}<Toggle title="Rays move with the music" note="Around the cover when it is in the middle: in the centred style, and for songs without lyrics." value={theme.nowRays} onselect={set("nowRays")} />{/if}
  <Toggle title="Lyrics" value={theme.lyrics} onselect={set("lyrics")} />
  {#if theme.lyrics}
    <Range title="Size of the lyrics" value={theme.lyricsSize} min={60} max={170} step={5} onselect={set("lyricsSize")} />
    <Choice title="Lyrics start" options={[["left", "Left"], ["centre", "Centre"]]} value={theme.lyricsAlign} onselect={set("lyricsAlign")} />
    <Range title="Visibility of the other lines" value={theme.lyricsFade} min={10} onselect={set("lyricsFade")} />
    <Choice title="What lights up" options={[["sweep", "Words, smoothly"], ["word", "Whole words"], ["line", "Whole line"]]} value={theme.lyricsWords} onselect={set("lyricsWords")} />
    <Choice title="Lines move" options={[["flow", "One after another"], ["smooth", "Together"], ["jump", "At once"]]} value={theme.lyricsScroll} onselect={set("lyricsScroll")} />
    <Range title="Speed of the lyrics" value={theme.lyricsSpeed} min={40} max={200} step={10} onselect={set("lyricsSpeed")} />
    <Range title="Blur of the other lines" value={theme.lyricsBlur} max={150} step={5} onselect={set("lyricsBlur")} />
    <Range title="Size of the current line" value={theme.lyricsGrow} min={100} max={115} onselect={set("lyricsGrow")} />
  {/if}
</section>

<section>
  <h2 class="heading">Motion</h2>
  <Choice title="Animations" options={[["full", "All"], ["reduced", "Fewer"], ["off", "None"]]} value={theme.motion} onselect={set("motion")} />
  {#if theme.motion !== "off"}<Range title="Speed of animations" value={theme.pace} min={40} max={200} step={10} onselect={set("pace")} />{/if}
</section>

<section>
  <h2 class="heading">Your own CSS</h2>
  <p class="quiet">For everything the options don't cover. It applies as you type. If something goes wrong, Ctrl + Alt + 0 resets the whole look.</p>
  <textarea
    class="field"
    rows="8"
    aria-label="Your own CSS"
    spellcheck="false"
    placeholder={":root { --accent: gold; }"}
    value={theme.css}
    oninput={(event) => change({ css: event.currentTarget.value })}></textarea>
</section>

<style>
  section {
    margin-top: 28px;
  }
  section > p {
    margin: 2px 0 12px;
    max-width: 66ch;
    line-height: 1.5;
  }
  .heading {
    margin-bottom: 4px;
  }
  .presets {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(168px, 1fr));
    gap: 10px 16px;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 10px;
  }
  .setting .actions {
    flex: none;
    margin: 0;
  }
  .own {
    display: flex;
    align-items: center;
    gap: 14px;
  }
  img {
    width: 88px;
    height: 50px;
    object-fit: cover;
    border-radius: var(--r-m);
  }
  .start {
    width: 240px;
  }
  option {
    background: var(--raised);
    color: var(--text);
  }
  textarea {
    height: auto;
    padding: 10px 12px;
    resize: vertical;
    font: 13px/1.5 "Cascadia Mono", Consolas, monospace;
  }
</style>
