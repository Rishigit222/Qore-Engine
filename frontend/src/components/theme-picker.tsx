"use client";
import { Sun, Moon, Monitor } from "lucide-react";
import { useTheme } from "next-themes";
import { useSyncExternalStore } from "react";
import { ToggleGroup } from "radix-ui";
const options = [
  ["light", "Light", Sun],
  ["dark", "Dark", Moon],
  ["system", "System", Monitor],
] as const;
const subscribe = () => () => {};
export function ThemePicker({ expanded = false }: { expanded?: boolean }) {
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const { theme, setTheme } = useTheme();
  return (
    <ToggleGroup.Root
      className="theme-picker"
      type="single"
      aria-label="Color theme"
      value={mounted ? (theme ?? "system") : ""}
      onValueChange={(value) => {
        if (value) setTheme(value);
      }}
    >
      {options.map(([value, label, Icon]) => (
        <ToggleGroup.Item
          key={value}
          value={value}
          title={label}
          aria-label={label}
          className={expanded ? "expanded" : ""}
        >
          <Icon size={16} />
          {expanded && label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
