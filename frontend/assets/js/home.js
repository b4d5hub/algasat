(() => {
  const rail = document.querySelector('.rail');
  const cards = [...rail.children];
  const dots = [...document.querySelectorAll('.dots button')];
  const [back, forward] = document.querySelectorAll('.rail-head button');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  let current = 0;

  // Trailing copies let the last sector align with the start of the track.
  cards.slice(0, 3).forEach(card => {
    const copy = card.cloneNode(true);
    copy.removeAttribute('id');
    copy.setAttribute('aria-hidden', 'true');
    rail.append(copy);
  });
  const stride = () => cards[1].getBoundingClientRect().left - cards[0].getBoundingClientRect().left;
  function show(index, animate = true) {
    current = (index + cards.length) % cards.length;
    rail.scrollTo({left: stride() * current, behavior: animate && !reduce.matches ? 'smooth' : 'instant'});
    mark(current);
  }
  function mark(index) {
    dots.forEach((dot,i) => dot.setAttribute('aria-current',String(i === index)));
  }
  rail.addEventListener('scroll', () => {
    const index = Math.round(rail.scrollLeft / stride());
    current = Math.min(index, cards.length - 1);
    mark(current);
  });
  back.onclick = () => show(current - 1);
  forward.onclick = () => show(current + 1);
  dots.forEach((dot,i) => dot.onclick = () => show(i));
  function fromHash() {
    const index = cards.findIndex(card => '#' + card.id === location.hash);
    if (index >= 0) show(index, false);
  }
  window.addEventListener('hashchange', fromHash);
  mark(0);
  fromHash();
})();
