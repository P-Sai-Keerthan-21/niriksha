import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AppContext, type AppState } from "../../src/renderer/app/context";
import { Table } from "../../src/renderer/components/table";
import { en } from "../../src/renderer/i18n/en";

const state: AppState = { t: en, language: "en", theme: "light", setPreferences: () => undefined };
const rows = ["file10.csv", "File2.csv", "அழைப்பு.csv", "file1.csv"].map((name, size) => ({ name, size }));

function show(pageSize?: number): void {
  render(
    <AppContext value={state}>
      <Table
        label="Files" rows={rows} rowKey={(one) => one.name} {...(pageSize && { pageSize })}
        columns={[
          { head: "File", cell: (one) => one.name, sort: (one) => one.name },
          { head: "Size", cell: (one) => one.size, sort: (one) => one.size },
          { head: "Actions", cell: () => "x" },
        ]}
      />
    </AppContext>,
  );
}
const names = (): (string | null | undefined)[] =>
  screen.getAllByRole("row").slice(1).map((row) => within(row).getAllByRole("cell")[0]?.textContent);

describe("a table", () => {
  it("sorts up, down and back to the order it came in, and says so", () => {
    show();
    const came = rows.map((one) => one.name);
    expect(names()).toEqual(came);
    const file = screen.getByRole("button", { name: "File" });
    fireEvent.click(file);
    expect(names()).toEqual(["file1.csv", "File2.csv", "file10.csv", "அழைப்பு.csv"]);
    expect(screen.getByRole("columnheader", { name: "File" })).toHaveAttribute("aria-sort", "ascending");
    fireEvent.click(file);
    expect(names()[0]).toBe("அழைப்பு.csv");
    expect(screen.getByRole("columnheader", { name: "File" })).toHaveAttribute("aria-sort", "descending");
    fireEvent.click(file);
    expect(names()).toEqual(came);
    expect(screen.getByRole("columnheader", { name: "File" })).not.toHaveAttribute("aria-sort");
  });
  it("offers no sorting where the order means nothing", () => {
    show();
    expect(screen.queryByRole("button", { name: "Actions" })).toBeNull();
  });
  it("sorts all rows, not only the page, and begins again at the first page", () => {
    show(2);
    expect(names()).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: en.common.next }));
    expect(names()).toEqual(["அழைப்பு.csv", "file1.csv"]);
    fireEvent.click(screen.getByRole("button", { name: "File" }));
    expect(names()).toEqual(["file1.csv", "File2.csv"]);
    expect(screen.getByText(en.common.page(1, 2, 4))).toBeInTheDocument();
  });
});
