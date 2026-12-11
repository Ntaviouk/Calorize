try {
  var t = localStorage.getItem('calorize.theme') || 'dark';
  document.documentElement.setAttribute('data-theme', t);
} catch (e) {}
