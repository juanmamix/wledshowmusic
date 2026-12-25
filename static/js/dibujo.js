// Dibujos sobre los LEDs, en el mismo formato que static/editor.html: {"#color": "0-15,30"} por tira.
export function empacar(leds) {
  const out = {};
  for (let i = 0; i < leds.length;) {
    let j = i;
    while (j + 1 < leds.length && leds[j + 1] === leds[i]) j++;
    if (leds[i]) (out[leds[i]] ||= []).push(i === j ? `${i}` : `${i}-${j}`);
    i = j + 1;
  }
  return Object.fromEntries(Object.entries(out).map(([c, r]) => [c, r.join(',')]));
}
export function desempacar(tira, n) {
  const leds = Array(n).fill('');
  for (const [color, rangos] of Object.entries(tira || {})) for (const r of rangos.split(',')) {
    const [a, b = a] = r.split('-').map(Number);
    for (let i = a; i <= b && i < n; i++) leds[i] = color;
  }
  return leds;
}
