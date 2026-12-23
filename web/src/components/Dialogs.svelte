<script>
  import { editTrack, library } from "../lib/library.svelte.js";
  import { closeDialog, ui } from "../lib/ui.svelte.js";

  let element = $state();
  let text = $state("");
  let fields = $state({ title: "", artist: "", album: "" });

  const SHORTCUTS = [
    ["Space", "Play or pause"],
    ["Ctrl + ← / →", "Previous or next song"],
    ["Ctrl + ↑ / ↓", "Volume"],
    ["M", "Mute"],
    ["S", "Shuffle"],
    ["R", "Repeat"],
    ["L", "Like the current song"],
    ["Q", "Queue"],
    ["F", "Full screen"],
    ["Ctrl + K", "Search"],
    ["Ctrl + V", "Open a copied YouTube link"],
    ["Alt + ← / →", "Back or forward"],
    ["Ctrl + Alt + 0", "Back to the standard look"],
  ];

  $effect(() => {
    const dialog = ui.dialog;
    if (!dialog || !element) return;
    if (dialog.name === "text") text = dialog.props.value ?? "";
    if (dialog.name === "editTrack") {
      const { track } = dialog.props;
      const names = track.artistIds.map((id) => library.artist(id)?.name).filter(Boolean);
      fields = {
        title: track.title,
        artist: names.join("; ") || track.artist,
        album: library.album(track.albumId)?.title ?? "",
      };
    }
    if (!element.open) element.showModal();
    queueMicrotask(() => {
      const field = element?.querySelector("input");
      field?.focus();
      field?.select();
    });
  });

  function submit(event) {
    event.preventDefault();
    const { name, props } = ui.dialog;
    if (name === "text") return text.trim() && closeDialog(text.trim());
    if (name === "editTrack") {
      const artists = fields.artist.split(";").map((part) => part.trim()).filter(Boolean);
      if (!fields.title.trim() || !artists.length) return;
      editTrack(props.track.id, { title: fields.title.trim(), artists, album: fields.album.trim() || null });
    }
    closeDialog(true);
  }
</script>

{#if ui.dialog}
  {const { name, props } = $derived(ui.dialog)}
  <dialog
    bind:this={element}
    aria-labelledby="dialog-title"
    oncancel={(event) => {
      event.preventDefault();
      closeDialog(null);
    }}
    onpointerdown={(event) => event.target === element && closeDialog(null)}
  >
    <form onsubmit={submit}>
      {#if name === "confirm"}
        <h2 class="heading" id="dialog-title">{props.title}</h2>
        {#if props.body}<p class="quiet">{props.body}</p>{/if}
        <footer>
          <button type="button" class="btn" onclick={() => closeDialog(false)}>Cancel</button>
          <button class="btn {props.danger ? 'danger' : 'primary'}">{props.confirm ?? "OK"}</button>
        </footer>
      {:else if name === "text"}
        <h2 class="heading" id="dialog-title">{props.title}</h2>
        <input class="field" bind:value={text} placeholder={props.placeholder} maxlength="200" aria-label={props.title} />
        <footer>
          <button type="button" class="btn" onclick={() => closeDialog(null)}>Cancel</button>
          <button class="btn primary" disabled={!text.trim()}>{props.confirm ?? "Save"}</button>
        </footer>
      {:else if name === "rights"}
        <h2 class="heading" id="dialog-title">Before your first download</h2>
        <p class="quiet">
          Download only music you have the right to copy: your own recordings, songs under a free licence, or songs whose
          owner allows it. YouTube's terms and the copyright law of your country apply to everything you save.
        </p>
        <footer>
          <button type="button" class="btn" onclick={() => closeDialog(false)}>Cancel</button>
          <button class="btn primary">I understand</button>
        </footer>
      {:else if name === "editTrack"}
        <h2 class="heading" id="dialog-title">Edit details</h2>
        <label><span class="quiet">Title</span><input class="field" bind:value={fields.title} maxlength="200" /></label>
        <label>
          <span class="quiet">Artists, separated by semicolons</span>
          <input class="field" bind:value={fields.artist} maxlength="200" />
        </label>
        <label><span class="quiet">Album</span><input class="field" bind:value={fields.album} maxlength="200" /></label>
        <footer>
          <button type="button" class="btn" onclick={() => closeDialog(null)}>Cancel</button>
          <button class="btn primary" disabled={!fields.title.trim() || !fields.artist.trim()}>Save</button>
        </footer>
      {:else if name === "shortcuts"}
        <h2 class="heading" id="dialog-title">Keyboard shortcuts</h2>
        <dl>
          {#each SHORTCUTS as [keys, what] (keys)}
            <dt>{what}</dt>
            <dd class="quiet">{keys}</dd>
          {/each}
        </dl>
        <footer><button class="btn">Close</button></footer>
      {/if}
    </form>
  </dialog>
{/if}

<style>
  dialog {
    width: min(420px, calc(100vw - 48px));
    padding: 0;
    border: 0;
    border-radius: var(--r-l);
    background: var(--raised);
    color: var(--text);
    box-shadow:
      0 0 0 1px var(--line-2),
      0 30px 80px rgb(0 0 0 / calc(0.6 * var(--drop)));
    animation: rise 200ms var(--ease);
  }
  dialog::backdrop {
    background: rgb(6 5 4 / 0.6);
    animation: fade 160ms;
  }
  @keyframes rise {
    from {
      opacity: 0;
      transform: translateY(10px);
    }
  }
  @keyframes fade {
    from {
      opacity: 0;
    }
  }
  form {
    display: grid;
    gap: 14px;
    padding: 22px;
  }
  p {
    line-height: 1.5;
  }
  label {
    display: grid;
    gap: 6px;
  }
  footer {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 6px;
  }
  dl {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 9px 24px;
    margin: 0;
  }
  dd {
    margin: 0;
    text-align: right;
  }
</style>
