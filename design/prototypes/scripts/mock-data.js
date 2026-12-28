const pages = {
  library: [
    "Documents",
    "Browse policies, track processing and manage access.",
    "Workspace",
    "folder",
  ],
  ask: [
    "Ask documents",
    "Ask a question and trace the answer to a source.",
    "Workspace",
    "chat",
  ],
  viewer: [
    "Source viewer",
    "Inspect pages, tables and extracted figures.",
    "Workspace",
    "book",
  ],
  login: [
    "Sign in",
    "Try a seeded identity or switch tenants.",
    "Access",
    "lock",
  ],
  people: [
    "People & groups",
    "Manage accounts and group membership.",
    "Administration",
    "people",
  ],
  activity: [
    "Activity",
    "Review service health and content-free events.",
    "Administration",
    "pulse",
  ],
  system: [
    "Design system",
    "Explore typography, color and controls.",
    "Reference",
    "grid",
  ],
};
const seed = {
  users: {
    alice: "Alice Chen",
    bob: "Bob Wilson",
    admin: "Maya Patel",
    isolated: "Kai Tan",
  },
  groups: { "Claims team": ["alice", "bob"], Underwriting: ["alice"] },
  disabled: [],
  docs: [
    "Horizon Health Plus.pdf",
    "Claims process.png",
    "Outpatient benefits.docx",
    "Travel protection.pdf",
    "Accident rider.pdf",
    "Dental schedule.pdf",
    "แบบฟอร์มเคลม.jpg",
    "Family health plan.pdf",
    "Provider network.docx",
    "Renewal terms.pdf",
    "Scanned application.pdf",
  ].map((name, i) => ({
    id: i + 1,
    name,
    owner: [1, 3, 6].includes(i) ? "bob" : "alice",
    grants:
      i === 1 || i === 2
        ? ["Claims team"]
        : [3, 6].includes(i)
          ? ["alice"]
          : [],
    status: { 3: "Processing", 4: "Failed", 10: "Quarantined" }[i] || "Ready",
    size: ["2.4 MB", "854 KB", "184 KB", "1.8 MB", "970 KB"][i % 5],
    date: "Dec " + (28 - i),
    limit: 5000 - i * 200,
  })),
  events: [
    ["09:42", "alice", "Upload accepted", 1],
    ["09:37", "bob", "Read granted", 2],
    ["09:24", "alice", "Retry requested", 5],
    ["09:16", "admin", "Group updated", "–"],
    ["08:55", "alice", "Cleanup complete", 32],
  ],
};
const paths = {
  book: "M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20",
  folder: "M2 7V5Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18V7H12",
  chat: "M8 19L3 22L4 16Q2 14 2 11A10 8.5 0 1 1 8 19M8 11H16M8 8H13",
  people:
    "M15 20V18A6 5 0 0 0 3 18V20M9 4A3.5 3.5 0 1 0 9.1 4M16 4Q22 7 16 11M18 14Q22 15 21 20",
  pulse: "M2 12H7L10 4L14 20L17 12H22",
  lock: "M5 10H19V21H5ZM8 10V7A4 4 0 0 1 16 7V10M12 14V17",
  grid: "M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z",
  upload: "M12 16V3M6 9L12 3L18 9M4 14V20H20V14",
  down: "M12 3V16M6 10L12 16L18 10M4 17V21H20V17",
  arrow: "M4 12H20M14 6L20 12L14 18",
  next: "M9 5L16 12L9 19",
  close: "M6 6L18 18M6 18L18 6",
  menu: "M3 6H21M3 12H21M3 18H21",
  search: "M10 3A7 7 0 1 0 10.1 3M15 15L21 21",
  more: "M5 12h.1M12 12h.1M19 12h.1",
};
