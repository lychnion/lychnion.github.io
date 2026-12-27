/* Counts visits to lychnion.com with Karida's own Plausible: no cookies, nothing
   stored in the browser. Our own few lines instead of Plausible's script, so no
   code from that server runs here. README, "Counting visits". */
(function () {
  if (location.host !== 'lychnion.com') return; // not on local previews
  var campaign = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term'];

  // The address without "#..." and without any query except campaign names.
  function page() {
    var kept = new URLSearchParams();
    new URLSearchParams(location.search).forEach(function (value, name) {
      if (campaign.indexOf(name) !== -1) kept.append(name, value);
    });
    var query = kept.toString();
    return location.origin + location.pathname + (query ? '?' + query : '');
  }

  // The website or Android app the visitor came from, never its page; null within this one.
  function from() {
    try {
      var url = new URL(document.referrer);
      return url.host === location.host ? null : url.protocol + '//' + url.host + '/';
    } catch (e) { return null; }
  }

  // name: "pageview", or the name of a goal in Plausible.
  function send(name) {
    fetch('https://plausible.karida.info/api/event', {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain' },
      body: JSON.stringify({ n: name, u: page(), d: 'lychnion.com', r: from() }),
      credentials: 'omit',
      keepalive: true
    }).catch(function () {});
  }

  // A page the browser loads ahead counts only once it is shown.
  if (document.prerendering) {
    document.addEventListener('prerenderingchange', function () { send('pageview'); }, { once: true });
  } else {
    send('pageview');
  }
  // Back or forward to a page the browser had kept: a visit too.
  window.addEventListener('pageshow', function (event) {
    if (event.persisted) send('pageview');
  });
  document.addEventListener('click', function (event) {
    if (event.target.closest('a[href^="mailto:hello@lychnion.com"]')) send('contact_email_clicked');
  });
})();
