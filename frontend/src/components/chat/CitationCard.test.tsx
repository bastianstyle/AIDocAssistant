import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CitationCard } from "@/components/chat/CitationCard";

describe("CitationCard", () => {
  it("renders source metadata and toggles excerpt visibility", () => {
    render(
      <CitationCard
        citation={{
          source_id: "S1",
          document_id: "doc-1",
          filename: "hr_policy.pdf",
          page_number: 2,
          chunk_id: "chunk-1",
          chunk_index: 0,
          section_title: "Remote Work",
          excerpt: "Employees receive up to 750 USD per year for equipment.",
          similarity_score: 0.87,
        }}
      />
    );

    expect(screen.getByText("S1")).toBeInTheDocument();
    expect(screen.getByText("hr_policy.pdf")).toBeInTheDocument();
    expect(screen.getByText(/Page 2/)).toBeInTheDocument();
    expect(screen.getByText("87% match")).toBeInTheDocument();
    expect(
      screen.queryByText(/750 USD per year/)
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button"));
    expect(screen.getByText(/750 USD per year/)).toBeInTheDocument();
  });

  it("omits page number when unavailable", () => {
    render(
      <CitationCard
        citation={{
          source_id: "S2",
          document_id: "doc-2",
          filename: "notes.md",
          page_number: null,
          chunk_id: "chunk-2",
          chunk_index: 0,
          section_title: null,
          excerpt: "Markdown content without page numbers.",
          similarity_score: 0.72,
        }}
      />
    );

    expect(screen.getByText("notes.md")).toBeInTheDocument();
    expect(screen.queryByText(/Page /)).not.toBeInTheDocument();
  });
});
