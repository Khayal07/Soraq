import { SearchApp } from "@/components/search-app";
import { requestLanguage } from "@/lib/i18n/server";

export default async function Home({ searchParams }: PageProps<"/">) {
  const { q } = await searchParams;
  const query = (Array.isArray(q) ? q[0] : q) ?? "";
  return <SearchApp initialLanguage={await requestLanguage()} initialQuery={query.trim()} />;
}
