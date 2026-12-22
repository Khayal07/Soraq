import { Alumni_Sans, Onest } from "next/font/google";

// Both have ə, ğ, ş, ı, İ and Cyrillic. Many popular fonts have no ə, so check before changing.
export const alumni = Alumni_Sans({
  subsets: ["latin", "latin-ext", "cyrillic"],
  variable: "--font-alumni",
});

export const onest = Onest({
  subsets: ["latin", "latin-ext", "cyrillic"],
  variable: "--font-onest",
});
