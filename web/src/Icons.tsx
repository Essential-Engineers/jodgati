const icons = {
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 6v6l4 2",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M3 12h18M12 3c-5 4-5 14 0 18 5-4 5-14 0-18Z",
  tag: "M3 13 13 3h8v8L11 21a1 1 0 0 1-1.5 0L3 14.5q-.7-.8 0-1.5ZM16.5 7.5h.1",
  camera: "M3 6.5h4L9 4h6l2 2.5h4q1 0 1 1v11q0 1-1 1H3q-1 0-1-1v-11q0-1 1-1ZM16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0",
  vernier: "M2 9h20v4H2ZM3 4v16l3-3v-4M13 4v16l-3-3V9M17 9v2M20 9v2",
  pulse: "M1 12h5l4-9 4 18 3-9h6",
  search: "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l6 6",
  pin: "M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  check: "M4 12l5 5L20 6",
  minus: "M5 12h14",
  plus: "M5 12h14M12 5v14",
};

export function Icon({ name }: { name: keyof typeof icons }) {
  return <svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.85" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]} /></svg>;
}

export function Bearing({ color = "#064fff" }: { color?: string }) {
  return <svg aria-hidden="true" viewBox="-24 -24 48 48" width="42" height="42" fill="none" stroke={color} strokeWidth="2.5">
    <circle r="22" /><circle r="11.5" />
    {Array.from({ length: 8 }, (_, i) => <circle key={i} cy="-16.75" r="3.8" transform={`rotate(${i * 45})`} />)}
  </svg>;
}
