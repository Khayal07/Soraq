import type { Dictionary } from "./dictionary";

const plurals = new Intl.PluralRules("ru");

function places(count: number): string {
  const forms: Partial<Record<Intl.LDMLPluralRule, string>> = { one: "место", few: "места" };
  return `${count} ${forms[plurals.select(count)] ?? "мест"}`;
}

export const ru: Dictionary = {
  title: "Soraq: поиск мест в Баку",
  description: "Напиши своими словами, что нужно, и мы найдём подходящие места в Баку.",
  language: "Язык",
  skipToResults: "К результатам",
  quoted: (text) => `«${text}»`,
  search: { label: "Поиск", placeholder: "Что ищешь?", submit: "Найти" },
  examplesTitle: "Например, так:",
  examples: ["чайхана рядом", "бар, открытый сейчас", "хочу покурить кальян", "кофейня с вайфаем"],
  point: {
    label: "От:",
    default: "площадь Фонтанов",
    device: "твоё местоположение",
    map: "точка на карте",
    useMine: "Рядом со мной",
    hint: "Чтобы сменить точку, нажми на карту",
  },
  location: {
    waiting: "Браузер спрашивает, где ты…",
    skip: "Искать от площади Фонтанов",
    denied: "Мы не знаем, где ты, поэтому ищем от площади Фонтанов",
    unavailable: "Не удалось определить, где ты, поэтому ищем от площади Фонтанов",
    outside: "Пока мы ищем только в Баку. Начали с площади Фонтанов",
    tapOutside: "Пока мы ищем только в Баку. Выбери точку в городе",
  },
  chips: { title: "Мы поняли так:", openNow: "открыто сейчас", wholeCity: "весь Баку" },
  notices: {
    widened: (distance) => `Рядом мало мест, поэтому искали в пределах ${distance}`,
    widenedForName: (distance) => `Рядом не нашли, поэтому искали в пределах ${distance}`,
    wholeCity: "Рядом не нашли, поэтому искали по всему Баку",
    noData: (attributes) => `${attributes}: об этом у нас пока нет данных`,
  },
  results: {
    title: "Результаты",
    count: places,
    first: (count) => `Лучшие ${places(count)}`,
    why: "Подходит:",
    also: "Ещё:",
    directions: "Маршрут",
    call: "Позвонить",
    source: "источник",
    oldListing: "по старому списку",
    newTab: "откроется в новом окне",
  },
  status: { open: "открыто", closed: "закрыто", unknown: "часы работы неизвестны" },
  loading: "Ищем…",
  slow: "Дольше обычного, подожди ещё немного…",
  retry: "Попробовать ещё раз",
  empty: {
    wholeCity: {
      title: "В Баку не нашли места с таким названием",
      hint: "Проверь, как пишется название, или напиши, что это за место: например, «чайхана».",
    },
    wholeCityOpenNow: {
      title: "В Баку нет открытых сейчас мест с таким названием",
      hint: "Убери «открыто сейчас», чтобы увидеть и закрытые.",
    },
    openNow: (distance) => `В пределах ${distance} нет открытых мест`,
    openNowHint: "Убери «открыто сейчас», чтобы увидеть и закрытые.",
    nothing: (distance) => `В пределах ${distance} ничего не нашли`,
    nothingHint: "Напиши другими словами или выбери другую точку на карте.",
    statedHint: "Укажи расстояние побольше или выбери другую точку на карте.",
    statedForNameHint: "Убери расстояние, и мы поищем по всему Баку.",
  },
  unsupported: {
    title: "Такое мы не ищем",
    hint: "Мы находим места, где поесть, выпить и покурить кальян. Можно написать так:",
  },
  notUnderstood: {
    title: "Не поняли, что ты ищешь",
    hint: "Напиши, какое место нужно, например так:",
  },
  blank: "Сначала напиши, что ищешь",
  errors: {
    invalid: {
      title: "Не получилось прочитать запрос",
      hint: "Напиши короче, не больше 300 символов.",
    },
    unreachable: {
      title: "Поиск сейчас не работает",
      hint: "Попробуй ещё раз чуть позже.",
    },
    timeout: {
      title: "Ответ идёт слишком долго",
      hint: "Попробуй ещё раз, обычно второй раз быстрее.",
    },
  },
  map: {
    label: "Карта результатов",
    loading: "Карта загружается…",
    failed: "Карта не открылась, но список работает.",
    zoomIn: "Приблизить",
    zoomOut: "Отдалить",
  },
  categories: {
    chayxana: "чайхана",
    hookah_lounge: "кальянная",
    coffee_shop: "кофейня",
    cafe: "кафе",
    restaurant: "ресторан",
    fast_food: "фастфуд",
    bar: "бар",
    tobacco_shop: "табачный магазин",
  },
  attributes: {
    quiet: { yes: "тихо", no: "не тихо" },
    wifi: { yes: "Wi-Fi", no: "нет Wi-Fi" },
    outdoor_seating: { yes: "места на улице", no: "нет мест на улице" },
    shows_football: { yes: "показывают футбол", no: "футбол не показывают" },
    late_night: { yes: "открыто после полуночи", no: "закрыто после полуночи" },
    cheap: { yes: "недорого", no: "дорого" },
    family_friendly: { yes: "для семьи", no: "не для семьи" },
    hookah: { yes: "кальян", no: "нет кальяна" },
    study_friendly: { yes: "для учёбы и работы", no: "не для учёбы и работы" },
    group_friendly: { yes: "для большой компании", no: "не для большой компании" },
    board_games: { yes: "настольные игры", no: "нет настольных игр" },
    desserts: { yes: "десерты", no: "нет десертов" },
  },
};
