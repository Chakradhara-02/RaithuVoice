import type { Metadata } from "next";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/newsreader";
import "@fontsource/noto-sans-telugu/400.css";
import "@fontsource/noto-sans-telugu/600.css";
import "./globals.css";
import { Workspace } from "@/components/workspace";

export const metadata: Metadata = {
  title: "RaithuVoice",
  description: "A Telugu voice assistant and farm dashboard.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="te"><body><Workspace>{children}</Workspace></body></html>;
}
