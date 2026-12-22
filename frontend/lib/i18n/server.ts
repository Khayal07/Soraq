import { cookies } from "next/headers";
import { LANGUAGE_COOKIE, readLanguage, type Language } from ".";

export async function requestLanguage(): Promise<Language> {
  return readLanguage((await cookies()).get(LANGUAGE_COOKIE)?.value);
}
