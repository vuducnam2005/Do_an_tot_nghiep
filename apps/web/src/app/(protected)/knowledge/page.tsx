import { redirect } from "next/navigation";

/** The document library is no longer a screen of its own; old bookmarks open the assistant. */
export default function KnowledgePage(): never {
  redirect("/assistant");
}
