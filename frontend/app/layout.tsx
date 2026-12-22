import type { Metadata, Viewport } from "next";
import { dictionaries } from "@/lib/i18n";
import { requestLanguage } from "@/lib/i18n/server";
import { alumni, onest } from "./fonts";
import "./globals.css";

export async function generateMetadata(): Promise<Metadata> {
  const { title, description } = dictionaries[await requestLanguage()];
  return { title, description };
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#e3eceb" },
    { media: "(prefers-color-scheme: dark)", color: "#0c2b36" },
  ],
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang={await requestLanguage()} className={`${alumni.variable} ${onest.variable}`}>
      <body>{children}</body>
    </html>
  );
}
