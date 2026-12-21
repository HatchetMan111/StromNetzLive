(function () {
  try {
    var params = new URLSearchParams(location.search);
    var query = params.get('theme');
    var stored = localStorage.getItem('sl-theme');
    var theme = 'dark';
    if (query) {
      theme = /^(hz|dunkel|dark)$/i.test(query) ? 'dark' : 'hell';
    } else if (stored === 'hell' || stored === 'dark') {
      theme = stored;
    }
    document.documentElement.dataset.theme = theme;
  } catch (e) {
    document.documentElement.dataset.theme = 'dark';
  }
})();
