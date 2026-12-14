import { notFound } from "next/navigation";
import QuizResultsPreview from "./QuizResultsPreview";

// Dev-only sandbox for the quiz's results screen: the real QuizV2Summary in
// the real session frame, against a finished session written out in the file
// beside this one. No sign-in, no database, no model. 404s in production.
export default function QuizResultsPreviewPage() {
  if (process.env.NODE_ENV === "production") notFound();
  return <QuizResultsPreview />;
}
