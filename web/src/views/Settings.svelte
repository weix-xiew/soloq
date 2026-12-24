<script>
  import { onMount } from "svelte";
  import { api } from "../lib/api.js";
  import { bytes, plural } from "../lib/format.js";
  import { saveSettings, settings } from "../lib/settings.svelte.js";
  import { askConfirm, openDialog, toast, ui } from "../lib/ui.svelte.js";
  import { replace, router } from "../lib/router.svelte.js";
  import { updates } from "../lib/updates.svelte.js";
  import Appearance from "../components/appearance/Appearance.svelte";
  import HelperNotice from "../components/HelperNotice.svelte";
  import PhoneSettings from "../components/PhoneSettings.svelte";
  import Slider from "../components/Slider.svelte";
  import Tabs from "../components/Tabs.svelte";
  import UpdateSettings from "../components/UpdateSettings.svelte";

  const TABS = [
    { id: "general", label: "General" },
    { id: "appearance", label: "Appearance" },
  ];
  const tab = $derived(router.query.tab === "appearance" ? "appearance" : "general");

  const QUALITY = [
    { id: "320", label: "320 kbps" },
    { id: "v0", label: "V0" },
    { id: "256", label: "256 kbps" },
    { id: "192", label: "192 kbps" },
    { id: "128", label: "128 kbps" },
  ];
  const NOTE = {
    320: "Largest files, about 2.4 MB per minute. Keeps everything the source has.",
    v0: "Variable bitrate. Sounds like 320 kbps and is usually smaller.",
    256: "About 1.9 MB per minute.",
    192: "About 1.4 MB per minute.",
    128: "Smallest files, about 1 MB per minute. Audibly weaker.",
  };

  let system = $state.raw(null);
  let engineBusy = $state(false);
  let crossfade = $state(null);

  const values = $derived(settings.values);
  const fade = $derived(crossfade ?? values.crossfade);
  const engine = $derived(system?.engine);

  async function refresh() {
    system = await api.get("/api/system").catch(() => system);
  }
  onMount(refresh);
  $effect(() => {
    if (ui.move?.finished) refresh();
  });

  async function attempt(task) {
    try {
      return await task();
    } catch (error) {
      toast(error.message, { kind: "error" });
    }
  }

  const changeFolder = () =>
    attempt(async () => {
      const { path } = await api.post("/api/settings/pick-folder");
      if (!path || path === values.music_dir) return;
      const move =
        system?.tracks > 0 &&
        (await askConfirm({
          title: "Move your music, too?",
          body: `New downloads will go to ${path}. SoloQ can also move the ${plural(system.tracks, "song")} you already have.`,
          confirm: "Move songs",
        }));
      if (move) await api.post("/api/settings/move-library", { path });
      else await saveSettings({ music_dir: path });
    });

  const runEngine = (action) =>
    attempt(async () => {
      engineBusy = true;
      try {
        const result = await api.post("/api/system/engine", { action });
        system = { ...system, engine: result };
        if (action === "check" && result.latest === result.current) toast("The download engine is up to date");
      } finally {
        engineBusy = false;
      }
    });

  async function clearHistory() {
    const sure = await askConfirm({
      title: "Clear your listening history?",
      body: "Play counts, recently played songs and recommendations start from zero. Your music stays.",
      confirm: "Clear history",
      danger: true,
    });
    if (sure) attempt(async () => (await api.post("/api/history/clear"), toast("History cleared")));
  }
</script>

{#snippet toggle(name, label)}
  <button class="switch" role="switch" aria-checked={values[name]} aria-label={label} onclick={() => saveSettings({ [name]: !values[name] })}>
    <i></i>
  </button>
{/snippet}

<div class="view">
  <h1 class="title">Settings</h1>
  <Tabs tabs={TABS} value={tab} label="Settings" onselect={(id) => replace(`/settings?tab=${id}`)} />

{#if tab === "appearance"}
  <Appearance />
{:else}

  <section>
    <h2 class="heading">Downloads</h2>
    {#if !updates.tools.ffmpeg}<HelperNotice />{/if}
    <div class="setting">
      <div>
        <h3>Music folder</h3>
        <p class="quiet path">{#each values.music_dir.split(/(?<=[\\/])/) as part, i (i)}{part}<wbr />{/each}</p>
        {#if ui.move}
          <p class="quiet num" role="status">
            {ui.move.finished
              ? ui.move.failed
                ? `Moved ${ui.move.done - ui.move.failed} songs. ${ui.move.failed} stayed in the old folder because they were in use or blocked.`
                : "All songs moved."
              : `Moving songs: ${ui.move.done} of ${ui.move.total}`}
          </p>
        {/if}
      </div>
      <button class="btn" disabled={ui.move && !ui.move.finished} onclick={changeFolder}>Change</button>
    </div>

    <div class="setting wrap">
      <div>
        <h3 id="quality">MP3 quality</h3>
        <p class="quiet">{NOTE[values.mp3_quality]}</p>
        <p class="faint">YouTube's best audio is converted once. A higher setting can't add detail the source lacks.</p>
      </div>
      <div class="segments" role="radiogroup" aria-labelledby="quality">
        {#each QUALITY as option (option.id)}
          <button
            role="radio"
            aria-checked={values.mp3_quality === option.id}
            class={{ on: values.mp3_quality === option.id }}
            onclick={() => saveSettings({ mp3_quality: option.id })}>{option.label}</button
          >
        {/each}
      </div>
    </div>

    <div class="setting">
      <div>
        <h3 id="parallel">Downloads at the same time</h3>
        <p class="quiet">More is faster on a good connection.</p>
      </div>
      <div class="segments" role="radiogroup" aria-labelledby="parallel">
        {#each [1, 2, 3, 4] as n (n)}
          <button
            class={["num", { on: values.parallel_downloads === n }]}
            role="radio"
            aria-checked={values.parallel_downloads === n}
            onclick={() => saveSettings({ parallel_downloads: n })}>{n}</button
          >
        {/each}
      </div>
    </div>

    <div class="setting">
      <div>
        <h3>Download engine</h3>
        <p class="quiet">
          {#if !engine}Checking…
          {:else if engine.restartNeeded}Updated. Restart SoloQ to use the new version.
          {:else if engine.latest && engine.latest !== engine.current}yt-dlp {engine.current}. Version {engine.latest} is available.
          {:else}yt-dlp {engine.current}. Update it when downloads stop working.{/if}
        </p>
      </div>
      {#if engine && !engine.restartNeeded}
        {const update = $derived(engine.latest && engine.latest !== engine.current)}
        <button class={["btn", { primary: update }]} disabled={engineBusy} onclick={() => runEngine(update ? "update" : "check")}>
          {engineBusy ? "Working…" : update ? "Update" : "Check for updates"}
        </button>
      {/if}
    </div>
  </section>

  <section>
    <h2 class="heading">Playback</h2>
    <div class="setting">
      <div>
        <h3>Crossfade</h3>
        <p class="quiet">{fade ? `Songs overlap for ${plural(fade, "second")}.` : "Off. Songs follow each other without a gap."}</p>
      </div>
      <div class="fade">
        <Slider
          value={values.crossfade}
          max={12}
          step={1}
          label="Crossfade in seconds"
          format={(value) => (value ? `${value} s` : "Off")}
          oninput={(value) => (crossfade = value)}
          onchange={(value) => {
            crossfade = null;
            saveSettings({ crossfade: value });
          }}
        />
        <span class="num quiet">{fade ? `${fade} s` : "Off"}</span>
      </div>
    </div>
    <div class="setting">
      <div>
        <h3>Keep playing when the window is closed</h3>
        <p class="quiet">SoloQ stays in the notification area while music plays. When nothing plays, closing the window quits.</p>
      </div>
      {@render toggle("background_play", "Keep playing when the window is closed")}
    </div>
  </section>

  <section>
    <h2 class="heading">Library</h2>
    <div class="setting">
      <div>
        <h3>Storage</h3>
        <p class="quiet num">
          {#if system}{plural(system.tracks, "song")}, {bytes(system.bytes)}. {bytes(system.freeBytes)} free on this drive.{:else}Counting…{/if}
        </p>
      </div>
    </div>
    <div class="setting">
      <div>
        <h3>Listening history</h3>
        <p class="quiet">Kept only on this computer. Used for Home and recommendations.</p>
      </div>
      <button class="btn" onclick={clearHistory}>Clear history</button>
    </div>
  </section>

  <section>
    <h2 class="heading">iPhone</h2>
    <PhoneSettings />
  </section>

  <section>
    <h2 class="heading">About</h2>
    <UpdateSettings />
    <div class="setting">
      <div><h3>Keyboard shortcuts</h3></div>
      <button class="btn" onclick={() => openDialog("shortcuts")}>Show</button>
    </div>
  </section>
{/if}
</div>

<style>
  .view {
    max-width: 820px;
  }
  .title {
    margin: 6px 0 10px;
  }
  section {
    margin-top: 28px;
  }
  .heading {
    margin-bottom: 4px;
  }
  .path {
    user-select: text;
    overflow-wrap: anywhere;
  }
  .fade {
    display: flex;
    align-items: center;
    gap: 14px;
    flex: none;
    width: 230px;
  }
  .fade span {
    width: 32px;
    text-align: right;
  }
</style>
