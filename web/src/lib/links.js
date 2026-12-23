const HOSTS = /^(?:(?:www|m|music)\.)?(?:youtube(?:-nocookie)?\.com|youtu\.be)$/i;

/** Whether pasted text is a YouTube or YouTube Music link. The server does the real parsing. */
export function isYouTubeLink(text) {
  const value = text?.trim() ?? "";
  if (!value || /\s/.test(value)) return false;
  try {
    const url = new URL(/^https?:\/\//i.test(value) ? value : `https://${value}`);
    return HOSTS.test(url.hostname) && (url.pathname.length > 1 || url.search.length > 1);
  } catch {
    return false;
  }
}
