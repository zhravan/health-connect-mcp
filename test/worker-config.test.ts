import { describe, expect, it } from "vitest";

describe("HealthHub Worker security primitives", () => {
  it("uses only read-only Google Health scopes", async () => {
    const source = await (await import("node:fs/promises")).readFile("src/worker.ts", "utf8");
    expect(source).toContain("googlehealth.activity_and_fitness.readonly");
    expect(source).toContain("googlehealth.health_metrics_and_measurements.readonly");
    expect(source).toContain("googlehealth.sleep.readonly");
    expect(source).not.toMatch(/googlehealth\.[^"]*\.write/);
  });

  it("does not expose the old Python worker as the deployment entrypoint", async () => {
    const config = await (await import("node:fs/promises")).readFile("wrangler.toml", "utf8");
    expect(config).toContain('main = "src/worker.ts"');
    expect(config).toContain('binding = "DB"');
  });
});
