const TABS = [
  { id: "dispatcher", label: "Dispatcher", path: "/" },
  { id: "driver", label: "Driver", path: "/driver" },
];

export function Tabs({ current }: { current: "dispatcher" | "driver" }) {
  const keep = window.location.search.includes("basemap=offline") ? "?basemap=offline" : "";
  return (
    <nav className="role-tabs" aria-label="View">
      {TABS.map((tab) => (
        <a key={tab.id} href={tab.path + keep} aria-current={tab.id === current ? "page" : undefined}>
          {tab.label}
        </a>
      ))}
    </nav>
  );
}
