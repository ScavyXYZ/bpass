const paths = {
  overview: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  camera: 'M3 6h12v12H3z M15 10l6-4v12l-6-4',
  door: 'M5 21V3h14v18 M3 21h18 M14 12h1',
  users:
    'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 3a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M22 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75',
  scan: 'M4 8V4h4 M16 4h4v4 M20 16v4h-4 M8 20H4v-4 M8 10h8 M8 14h8',
  shield: 'M12 3l8 4v6c0 5-8 8-8 8s-8-3-8-8V7z M8 12l3 3 5-5',
  events: 'M8 3h8v4H8z M8 5H4v16h16V5h-4 M8 11h8 M8 15h5',
  chart: 'M3 3v18h18 M7 16l4-5 4 2 5-7',
  hardware: 'M7 7h10v10H7z M3 9h4 M3 15h4 M17 9h4 M17 15h4 M9 3v4 M15 3v4 M9 17v4 M15 17v4',
  monitor: 'M3 4h18v13H3z M8 21h8 M12 17v4 M6 10h3l2-3 3 6 2-3h2',
  settings: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M9 3h6l1 3 3 1 2 5-2 5-3 1-1 3H9l-1-3-3-1-2-5 2-5 3-1z',
  plus: 'M12 5v14 M5 12h14',
  full: 'M8 3H3v5 M16 3h5v5 M21 16v5h-5 M8 21H3v-5',
  refresh: 'M20 7v5h-5 M4 17v-5h5 M6 7a7 7 0 0 1 12-1l2 6 M4 12l2 6a7 7 0 0 0 12-1',
  logout: 'M9 3H3v18h6 M9 12h12 M17 8l4 4-4 4',
  sun: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1',
  close: 'M6 6l12 12 M6 18L18 6',
  play: 'M7 3l14 9-14 9z',
  stop: 'M5 5h14v14H5z',
};
export function icon(name) {
  return `<svg aria-hidden="true" class="icon" viewBox="0 0 24 24"><path d="${paths[name] || paths.overview}"/></svg>`;
}
