const paths = {
  book: "M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20",
  folder: "M2 7V5Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18V7H12",
  chat: "M8 19L3 22L4 16Q2 14 2 11A10 8.5 0 1 1 8 19M8 11H16M8 8H13",
  upload: "M12 16V3M6 9L12 3L18 9M4 14V20H20V14",
  search: "M10 3A7 7 0 1 0 10.1 3M15 15L21 21",
  menu: "M3 6H21M3 12H21M3 18H21",
  more: "M5 12h.1M12 12h.1M19 12h.1",
  clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7v5l3 2",
  arrow: "M4 12H20M14 6L20 12L14 18",
};
export function Icon({ name }: { name: keyof typeof paths }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={name === "more" ? 3.4 : 1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name]} />
    </svg>
  );
}
export function Mark({ chat = false }: { chat?: boolean }) {
  return (
    <span className="logo">
      <Icon name={chat ? "chat" : "book"} />
    </span>
  );
}
