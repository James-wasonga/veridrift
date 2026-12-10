// Plain (server-safe) module: imported by the root layout and by lib/prefs.ts.
export const THEME_KEY = "veridrift.theme";
export const SIDEBAR_KEY = "veridrift.sidebar";

/** Runs in <head> before paint: applies the saved theme (default dark) and sidebar state. */
export const PREFS_SCRIPT = `(function(){try{var d=document.documentElement;var t=localStorage.getItem("${THEME_KEY}");d.setAttribute("data-theme",t==="light"?"light":"dark");if(localStorage.getItem("${SIDEBAR_KEY}")==="collapsed")d.setAttribute("data-sidebar","collapsed")}catch(e){}})()`;
