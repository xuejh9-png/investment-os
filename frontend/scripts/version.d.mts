export const VERSION: { python: string; semver: string; product: string };
export function syncVersions(write?: boolean): void;
export function buildInfo(): {
  productVersion: string;
  version: string;
  commit: string;
  builtAt: string;
  dirty: boolean;
};
