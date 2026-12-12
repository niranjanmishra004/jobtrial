// Apply the saved theme before first paint — no flash. Default is light.
// Kept in a separate file so the page can use a strict CSP (no inline scripts).
try {
  var dark = localStorage.getItem('jobtrail:theme') === 'dark';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light';
} catch (e) {}
