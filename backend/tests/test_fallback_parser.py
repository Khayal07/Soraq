import pytest

from app.services.fallback_parser import parse_with_rules


def categories(query: str) -> set[str]:
    return {category.value for category in parse_with_rules(query).categories}


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("yaxında çayxana", {"chayxana"}),
        ("yaxinda cayxana var?", {"chayxana"}),
        ("чайхана рядом", {"chayxana"}),
        ("tea house near me", {"chayxana"}),
        ("çay içmək istəyirəm", {"chayxana"}),
        ("где попить чай", {"chayxana"}),
        ("qəlyan çəkmək istəyirəm", {"hookah_lounge"}),
        ("кальянная поблизости", {"hookah_lounge"}),
        ("shisha place", {"hookah_lounge"}),
        ("coffee shop with wifi", {"coffee_shop"}),
        ("kofe içmək istəyirəm", {"coffee_shop"}),
        ("кофейня рядом", {"coffee_shop"}),
        ("qəhvəxana axtarıram", {"coffee_shop"}),
        ("qehvexana", {"coffee_shop"}),
        ("qəhvə içməyə yer", {"coffee_shop"}),
        ("kofexana", {"coffee_shop"}),
        ("наргиле рядом", {"hookah_lounge"}),
        ("где покурить наргилу", {"hookah_lounge"}),
        ("open now cafe", {"cafe"}),
        ("yaxın kafelər", {"cafe"}),
        ("уютное кафе", {"cafe"}),
        ("2 km-də restoran", {"restaurant"}),
        ("хороший ресторан", {"restaurant"}),
        ("restaurants nearby", {"restaurant"}),
        ("acmışam, yaxında fast food", {"fast_food"}),
        ("fastfud harda var", {"fast_food"}),
        ("фастфуд рядом", {"fast_food"}),
        ("dönər yemək istəyirəm", {"fast_food"}),
        ("pivə içmək üçün bar", {"bar"}),
        ("barlar harada", {"bar"}),
        ("паб с пивом", {"bar"}),
        ("irish pub", {"bar"}),
        ("сигареты купить", {"tobacco_shop"}),
        ("siqaret harda alım", {"tobacco_shop"}),
        ("tobacco shop", {"tobacco_shop"}),
        ("yaxında çayxana və ya kafe", {"chayxana", "cafe"}),
    ],
)
def test_categories(query: str, expected: set[str]) -> None:
    assert categories(query) == expected


@pytest.mark.parametrize(
    "query",
    ["harda qelyan satilir", "qəlyan almaq istəyirəm", "купить кальян", "where is hookah sold"],
)
def test_buying_hookah_means_a_tobacco_shop(query: str) -> None:
    assert categories(query) == {"tobacco_shop"}


def test_smoking_hookah_also_sets_the_attribute() -> None:
    assert parse_with_rules("qəlyan çəkmək istəyirəm").attributes == ("hookah",)


@pytest.mark.parametrize(
    "query",
    [
        "Qəlyanaltı etmək istəyirəm",  # breakfast, not hookah
        "Nargilə dairəsi",  # a location
        "barədə məlumat",  # "about", not a bar
        "чайка",  # a seagull
        "qəhvəyi divan",  # brown, not coffee
        "Lavazza harda?",
    ],
)
def test_near_misses_give_no_category(query: str) -> None:
    assert categories(query) == set()


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("kofe 500 m", 500),
        ("500m kafe", 500),
        ("kofe, 500 metr içində", 500),
        ("500 metrlik məsafədə", 500),
        ("в радиусе 300 метров", 300),
        ("2 km-də restoran", 2000),
        ("кафе 2 км", 2000),
        ("1,5 km", 1500),
        ("1.5 км", 1500),
        ("3 kilometr", 3000),
        ("1 000 m", 1000),
        ("1 500 м", 1500),
        ("1,000 meters", 1000),
        ("1.500 metr", 1500),
        ("1,500 km", 1500),
        ("10 dəqiqə", 800),
        ("piyada 10 dəqiqəlik məsafədə kofe", 800),
        ("5 минут пешком", 400),
        ("15 min walk", 1200),
        ("bar 20 km", 10_000),  # kept within the allowed range
        ("kafe 50 m", 100),
        ("500 m, 10 dəqiqə", 500),  # an explicit distance wins
        ("yaxında kafe", None),
        ("28 May metrosu", None),
        ("3 manata kofe", None),
        ("24 saat açıq market", None),
        ("24 hours open cafe", None),
        ("kafe, saat 10-da açıq", None),
        ("кафе открыто сейчас", None),
        ("yarım saat piyada", 2400),
        ("yarim saat mesafede kafe", 2400),
        ("полчаса пешком", 2400),
        ("в получасе ходьбы", 2400),
        ("half an hour walk", 2400),
        ("bir saat piyada", 4800),
        ("час пешком", 4800),
        ("an hour on foot", 4800),
        ("2 saat piyada", 9600),
        ("maşınla 10 dəqiqə", 4000),
        ("masinla 10 deqiqe", 4000),
        ("5 минут на машине", 2000),
        ("15 minutes by car", 6000),
        ("20 min drive", 8000),
        ("yarım saat maşınla", 10_000),  # 12 km, kept within the allowed range
        # Hours without a word for travel are a time of day or a length of stay
        ("24 часа кафе", None),
        ("кафе работает 24 часа", None),
        ("бар в 2 часа ночи", None),
        ("bar открыт до 2 часов", None),
        ("çay içmək üçün kafe, 2 saat oturmaq", None),
        ("yarım saat", None),
    ],
)
def test_radius(query: str, expected: int | None) -> None:
    assert parse_with_rules(query).radius_m == expected


@pytest.mark.parametrize(
    "query",
    [
        "indi açıq kafe",
        "açıq çayxana var indi?",
        "hansı bar açıqdır",
        "кальянная поблизости, открыта сейчас",
        "что открыто",
        "ищу открытое сейчас кафе",
        "open now cafe",
        "shisha place open right now",
    ],
)
def test_open_now(query: str) -> None:
    assert parse_with_rules(query).open_now is True


@pytest.mark.parametrize(
    "query", ["acmışam, yaxında fast food", "çox acam", "голоден, хочу шаурму", "I'm hungry"]
)
def test_hunger_is_not_open_now(query: str) -> None:
    assert parse_with_rules(query).open_now is False


@pytest.mark.parametrize(
    "query",
    [
        "açıq havada kafe",
        "indi açıq havada oturmaq istəyirəm",
        "кафе с открытой террасой",
        "открытая веранда",
        "indi kafeyə gedirəm",
        "yaxında çayxana",
    ],
)
def test_outdoors_is_not_open_now(query: str) -> None:
    assert parse_with_rules(query).open_now is False


@pytest.mark.parametrize(
    "query",
    [
        "",
        "   ",
        "salam necəsən",
        "☕️🔥",
        "\u0000",
        "\ud800",
        "9" * 300,
        "9" * 290 + " km",
        "%_\\'\"",
    ],
)
def test_anything_else_is_a_plain_search(query: str) -> None:
    filters = parse_with_rules(query)

    assert filters.intent == "search"
    assert (filters.categories, filters.attributes, filters.radius_m) == ((), (), None)
    assert (filters.open_now, filters.name_query) == (False, None)
