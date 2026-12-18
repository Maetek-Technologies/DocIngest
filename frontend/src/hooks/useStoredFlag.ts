import { useCallback, useState } from "react";

// A boolean remembered in this browser. Falls back to the default when storage is unavailable.
export function useStoredFlag(
  key: string,
  defaultValue = false
): [boolean, (value: boolean) => void] {
  const [value, setValue] = useState<boolean>(() => {
    try {
      const stored = localStorage.getItem(key);
      return stored === null ? defaultValue : stored === "true";
    } catch {
      return defaultValue;
    }
  });
  const update = useCallback(
    (next: boolean) => {
      setValue(next);
      try {
        localStorage.setItem(key, String(next));
      } catch {
        /* storage disabled */
      }
    },
    [key]
  );
  return [value, update];
}
