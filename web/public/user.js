'use strict';
(function () {
  var directory = document.getElementById('directory');
  var profile = document.getElementById('profile');
  var status = document.getElementById('status');
  var search = document.getElementById('search');
  var timer;
  function esc(value) { return String(value || '').replace(/[&<>"']/g, function (c) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]); }); }
  function setBusy(message) { status.textContent = message; status.className = 'status'; }
  function renderShops(shops) {
    directory.innerHTML = shops.map(function (shop) {
      var summary = shop.description || 'View shop details and contact information.';
      return '<a class="shop-card" href="/user/' + encodeURIComponent(shop.slug) + '" data-slug="' + esc(shop.slug) + '"><span class="avatar">' + esc((shop.display_name || 'S').slice(0,1).toUpperCase()) + '</span><span class="shop-info"><h2>' + esc(shop.display_name) + '</h2><p>' + esc(summary) + '</p>' + (shop.address ? '<span class="place">' + esc(shop.address) + '</span>' : '') + '</span><span class="chevron" aria-hidden="true">›</span></a>';
    }).join('');
    status.textContent = shops.length ? shops.length + (shops.length === 1 ? ' shop' : ' shops') + ' available' : 'No published shops found. Try another search.';
  }
  async function loadShops(query) {
    setBusy('Searching shops…'); profile.hidden = true; directory.hidden = false;
    try {
      var response = await fetch('/api/public/shops?q=' + encodeURIComponent(query || ''));
      if (!response.ok) throw new Error('Could not load shops');
      renderShops(await response.json());
    } catch (_) { status.textContent = 'Shops could not be loaded. Please try again.'; status.className = 'status error'; }
  }
  async function loadProfile(slug) {
    directory.hidden = true; profile.hidden = false; setBusy('Loading shop profile…'); profile.innerHTML = '';
    try {
      var response = await fetch('/api/public/shops/' + encodeURIComponent(slug));
      if (!response.ok) throw new Error('not found');
      var shop = await response.json();
      profile.innerHTML = '<article class="profile"><button class="back" type="button">← All shops</button><div class="profile-identity"><span class="avatar">' + esc((shop.display_name || 'S').slice(0,1).toUpperCase()) + '</span><span class="eyebrow">SHOP PROFILE</span></div><h1>' + esc(shop.display_name) + '</h1><p class="profile-copy">' + esc(shop.description || 'This shop has not added a description yet.') + '</p>' + (shop.address ? '<div class="detail"><b>Location</b><span>' + esc(shop.address) + '</span></div>' : '') + (shop.public_phone ? '<div class="detail"><b>Contact</b><a href="tel:' + esc(shop.public_phone) + '">' + esc(shop.public_phone) + '</a></div>' : '') + '</article>';
      profile.querySelector('.back').addEventListener('click', function () { history.pushState({}, '', '/user'); loadShops(search.value); });
      status.textContent = '';
    } catch (_) { profile.hidden = true; directory.hidden = false; status.textContent = 'This shop profile is unavailable.'; status.className = 'status error'; }
  }
  function route() { var slug = decodeURIComponent(location.pathname.replace(/^\/user\/?/, '')); if (slug) loadProfile(slug); else loadShops(search.value); }
  search.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { history.replaceState({}, '', '/user'); loadShops(search.value); }, 220); });
  directory.addEventListener('click', function (event) { var card = event.target.closest('[data-slug]'); if (!card) return; event.preventDefault(); history.pushState({}, '', card.href); loadProfile(card.dataset.slug); });
  window.addEventListener('popstate', route);
  route();
}());
