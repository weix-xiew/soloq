<script>
  import { api } from "../lib/api.js";
  import { download } from "../lib/downloads.svelte.js";
  import { navigate } from "../lib/router.svelte.js";
  import { findShareCode, sharePath } from "../lib/share.js";
  import Icon from "./Icon.svelte";

  /** Paste a link: a song downloads at once, a playlist or album opens so you can choose. */
  let value = $state("");
  let busy = $state(false);
  let error = $state(null);

  async function submit(event) {
    event?.preventDefault();
    const url = value.trim();
    if (!url || busy) return;
    const code = findShareCode(url);
    if (code) return navigate(sharePath(code));
    busy = true;
    error = null;
    try {
      const found = await api.get(`/api/yt/resolve?url=${encodeURIComponent(url)}`);
      if (found.kind === "track") await download([found.track]);
      else navigate(`/yt/${found.kind}/${encodeURIComponent(found.id)}`);
      value = "";
    } catch (failure) {
      error = failure.message;
    } finally {
      busy = false;
    }
  }

  function paste(event) {
    const text = event.clipboardData.getData("text").trim();
    if (!/^https?:\/\//i.test(text) && !findShareCode(text)) return;
    event.preventDefault();
    value = text;
    submit();
  }
</script>

<form onsubmit={submit}>
  <div class="box">
    <Icon name="link" size={17} />
    <input
      class="field"
      bind:value
      onpaste={paste}
      placeholder="Paste a YouTube link or a friend's playlist code"
      aria-label="YouTube link or playlist code"
      aria-invalid={Boolean(error)}
      spellcheck="false"
    />
  </div>
  <button class="btn primary" disabled={!value.trim() || busy}>{busy ? "Checking…" : "Download"}</button>
</form>
{#if error}<p role="alert">{error}</p>{/if}

<style>
  form {
    display: flex;
    gap: 8px;
    max-width: 620px;
  }
  .box {
    position: relative;
    flex: 1;
  }
  .box > :global(svg) {
    position: absolute;
    left: 12px;
    top: 10px;
    color: var(--text-3);
    pointer-events: none;
  }
  .field {
    height: 38px;
    padding-left: 38px;
  }
  .btn {
    height: 38px;
    min-width: 96px;
  }
  p {
    margin-top: 8px;
    color: var(--danger);
  }
</style>
