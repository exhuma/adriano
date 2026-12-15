import { readdirSync } from "node:fs";
import path from "node:path";

/** Recursively collect every file under `dir` whose name ends in one of `exts`. */
export function collectFiles(dir: string, exts: string[]): string[] {
  const files: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const entryPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectFiles(entryPath, exts));
    } else if (exts.some((ext) => entry.name.endsWith(ext))) {
      files.push(entryPath);
    }
  }
  return files;
}
