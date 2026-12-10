document.addEventListener('click', function (e) {
  const details = e.target.closest('details.inline-details');
  document.querySelectorAll('details.inline-details[open]').forEach(function (d) {
    if (d !== details && !d.contains(e.target)) d.removeAttribute('open');
  });
});
