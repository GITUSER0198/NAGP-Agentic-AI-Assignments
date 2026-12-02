"use strict";

const advancedMode = $("advanced-mode");
advancedMode.checked = advancedEnabled();
advancedMode.addEventListener("change", () => {
  if (advancedMode.checked) localStorage.setItem(ADVANCED_KEY, "1");
  else localStorage.removeItem(ADVANCED_KEY);
});
window.addEventListener("storage", (event) => {
  if (event.key === ADVANCED_KEY || event.key === null) advancedMode.checked = advancedEnabled();
});
