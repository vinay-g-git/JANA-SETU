const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function setup(reduced = false) {
  const events = {};
  const styles = {};
  const navigation = [];
  const scrolls = [];
  let now = 1000;
  const stage = {style: {setProperty: (key, value) => { styles[key] = value; }}};
  const film = {offsetHeight: 3900, offsetTop: 0, querySelector: () => stage};
  const window = {scrollY: 0, innerHeight: 1000,
    matchMedia: () => ({matches: reduced, addEventListener() {}}),
    addEventListener: (name, callback) => { events[name] = callback; },
    scrollTo: options => { scrolls.push(options.top); },
    location: {assign: url => navigation.push(url)}};
  vm.runInNewContext(fs.readFileSync('web/home.js', 'utf8'), {
    window, document: {getElementById: () => film}, requestAnimationFrame: fn => fn(), Math, Date: {now: () => now},
  });
  return {window, events, styles, navigation, scrolls, advance: () => { now += 1000; }};
}

const animated = setup();
animated.events.touchmove();
animated.window.scrollY = 725;
animated.events.scroll();
assert(Number(animated.styles['--front-scale']) > 1);
assert.equal(Number(animated.styles['--left-opacity']), 0);
animated.window.scrollY = 1450;
animated.events.scroll();
assert.equal(Number(animated.styles['--left-opacity']), 1);
assert.equal(Number(animated.styles['--right-opacity']), 0);
assert.equal(animated.navigation.length, 0);
animated.window.scrollY = 2175;
animated.events.scroll();
assert.equal(Number(animated.styles['--right-opacity']), 1);
animated.window.scrollY = 2900;
animated.events.scroll();
assert.deepEqual(animated.navigation, ['submit.html#auth-box']);

const restored = setup();
restored.window.scrollY = 2900;
restored.events.pageshow();
restored.events.scroll();
assert.equal(restored.navigation.length, 0);

const stepped = setup();
for (let index = 0; index < 3; index++) {
  stepped.events.wheel({deltaY: 100, ctrlKey: false, preventDefault() {}});
  stepped.window.scrollY = stepped.scrolls.at(-1);
  stepped.events.scroll();
  stepped.advance();
}
assert.deepEqual(stepped.scrolls, [696, 1508, 2436]);
stepped.events.wheel({deltaY: 100, ctrlKey: false, preventDefault() {}});
assert.deepEqual(stepped.navigation, ['submit.html#auth-box']);

const reduced = setup(true);
reduced.events.wheel({deltaY: 100, ctrlKey: false, preventDefault() { throw Error('should not intercept reduced motion'); }});
reduced.window.scrollY = 2900;
reduced.events.scroll();
assert.equal(reduced.navigation.length, 0);
console.log('Home scroll, sign-in transition, back navigation and reduced motion passed.');
