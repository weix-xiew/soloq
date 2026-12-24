<script>
  import { onMount } from "svelte";
  import { ago } from "../lib/format.js";
  import { changePhone, loadPhone, phone } from "../lib/phone.svelte.js";
  import { qr, qrPath } from "../lib/qr.js";
  import { askConfirm, toast } from "../lib/ui.svelte.js";

  const status = $derived(phone.status);
  const code = $derived(status?.link ? qr(status.link) : null);

  onMount(loadPhone);

  async function copy() {
    try {
      await navigator.clipboard.writeText(status.link);
      toast("Link copied. Treat it like a password.");
    } catch {
      toast("Windows didn't allow copying. Try again.", { kind: "error" });
    }
  }

  async function renew() {
    const sure = await askConfirm({
      title: "Disconnect all phones?",
      body: "SoloQ makes a new code. Music that is already on a phone stays there, but the phone has to scan the new code to copy more.",
      confirm: "Disconnect",
      danger: true,
    });
    if (sure) changePhone("renew");
  }
</script>

<div class="setting">
  <div>
    <h3>Copy music to an iPhone</h3>
    <p class="quiet">
      The SoloQ app on your iPhone copies your songs, playlists and lyrics over your home Wi-Fi. After that it plays them anywhere, without this
      computer.
    </p>
    {#if status?.error}<p class="bad">{status.error}</p>{/if}
  </div>
  <button
    class="switch"
    role="switch"
    aria-checked={status?.on ?? false}
    aria-label="Copy music to an iPhone"
    disabled={!status || phone.busy}
    onclick={() => changePhone(status.on ? "off" : "on")}><i></i></button
  >
</div>

{#if code}
  <div class="pair">
    <svg viewBox="-4 -4 {code.length + 8} {code.length + 8}" role="img" aria-label="Code for connecting an iPhone" shape-rendering="crispEdges">
      <rect x="-4" y="-4" width="100%" height="100%" fill="#fff" />
      <path d={qrPath(code)} fill="#000" />
    </svg>
    <div>
      <ol class="quiet">
        <li>Connect the iPhone to the same Wi-Fi as this computer.</li>
        <li>Open SoloQ on the iPhone, tap Scan code and point it here.</li>
        <li>If Windows asks whether SoloQ may use the network, choose Allow.</li>
      </ol>
      <p class="faint" role="status">
        {status.seen ? `${status.seen.name} was here ${ago(status.seen.at)}.` : "Waiting for a phone."}
      </p>
      <div class="actions">
        <button class="btn" onclick={copy}>Copy link</button>
        <button class="btn" disabled={phone.busy} onclick={renew}>Disconnect all phones</button>
      </div>
    </div>
  </div>
{/if}

<style>
  .pair {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 24px;
    padding: 16px 0 20px;
  }
  .pair > div {
    flex: 1 1 280px;
  }
  svg {
    width: 208px;
    border-radius: 12px;
  }
  ol {
    margin: 0;
    padding-left: 1.3em;
    line-height: 1.7;
  }
  .faint {
    margin: 10px 0 14px;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
</style>
