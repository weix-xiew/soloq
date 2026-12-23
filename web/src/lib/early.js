// Runs before everything else: the page is styled before it is drawn, and opens where the user wants to start.
import { startPath, startTheme } from "./theme.svelte.js";

startTheme();
if (!location.hash && startPath() !== "/") history.replaceState(null, "", `#${startPath()}`);
