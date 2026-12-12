import pytest

from jr_jobs_tracker.classify import classify_level, classify_modality, redact
from jr_jobs_tracker.models import Level, Modality


@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (("Júnior",), Level.JUNIOR),
        (("junior",), Level.JUNIOR),
        (("Estágio",), Level.ESTAGIO),
        (("Estagiário",), Level.ESTAGIO),
        (("TRAINEE",), Level.TRAINEE),
        (("CLT", "Python", "Júnior"), Level.JUNIOR),
    ],
)
def test_level_from_labels(labels: tuple[str, ...], expected: Level) -> None:
    assert classify_level(labels, "Vaga sem pista no título") == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("[Remoto] Dev java junior - DB1", Level.JUNIOR),
        ("AI Engineer Jr. na Empresa", Level.JUNIOR),
        ("Full Cycle Developer (Júnior) na Coodesh", Level.JUNIOR),
        ("DESENVOLVEDOR JÚNIOR", Level.JUNIOR),
        ("[Remoto] Estágio em Engenharia de IA", Level.ESTAGIO),
        ("Estagiário de desenvolvimento", Level.ESTAGIO),
        ("estagio em backend", Level.ESTAGIO),
        ("Programa Trainee 2027", Level.TRAINEE),
        ("[BH] Early Career Software Engineer", Level.JUNIOR),
        ("Developer ASP.NET/C# Junior/Pleno - Dimensa", Level.JUNIOR),
    ],
)
def test_level_from_title(title: str, expected: Level) -> None:
    assert classify_level((), title) == expected


@pytest.mark.parametrize(
    ("labels", "title", "expected"),
    [
        (("Júnior", "Estágio"), "Vaga sem pista no título", Level.ESTAGIO),
        (("Júnior", "Trainee"), "Vaga sem pista no título", Level.TRAINEE),
        ((), "Dev Jr / Estágio em backend", Level.ESTAGIO),
        ((), "Trainee para Dev Júnior", Level.TRAINEE),
    ],
)
def test_two_signals_the_narrower_level_wins(
    labels: tuple[str, ...], title: str, expected: Level
) -> None:
    assert classify_level(labels, title) == expected


def test_junior_signal_in_title_wins_over_pleno_label() -> None:
    assert classify_level(("Pleno", "CLT"), "Developer Junior/Pleno") == Level.JUNIOR


@pytest.mark.parametrize(
    ("labels", "title"),
    [
        (("Pleno",), "[Remoto] Angular Front-End Developer Pleno"),
        (("Sênior",), "Senior Back-end developer Java"),
        ((), "[PT-BR] - Regras para divulgação de vagas."),
        ((), "Desenvolvedor Juniores?"),
        ((), "Jrsoft contrata dev pleno"),
    ],
)
def test_non_entry_level_is_left_out(labels: tuple[str, ...], title: str) -> None:
    assert classify_level(labels, title) is None


@pytest.mark.parametrize(
    ("labels", "title", "expected"),
    [
        (("Remoto",), "Dev", Modality.REMOTO),
        (("Híbrido",), "Dev", Modality.HIBRIDO),
        (("hibrido",), "Dev", Modality.HIBRIDO),
        (("Presencial",), "Dev", Modality.PRESENCIAL),
        ((), "[Remoto] Dev Júnior", Modality.REMOTO),
        ((), "Junior Developer (Remote)", Modality.REMOTO),
        ((), "Dev Jr - Home Office", Modality.REMOTO),
        ((), "[São Paulo - Híbrido] Dev Jr", Modality.HIBRIDO),
        ((), "[Curitiba - Presencial] Dev Jr", Modality.PRESENCIAL),
        ((), "[Nova Lima, Brasil] Dev Júnior", Modality.NAO_INFORMADO),
        (("Remoto",), "[Recife - Híbrido] Dev Jr", Modality.REMOTO),
    ],
)
def test_modality(labels: tuple[str, ...], title: str, expected: Modality) -> None:
    assert classify_modality(labels, title) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Dev Jr - envie CV para rh.vagas@empresa.com.br", "Dev Jr - envie CV para [redigido]"),
        ("Dev Jr - whatsapp (11) 98765-4321", "Dev Jr - whatsapp [redigido]"),
        ("Dev Jr - ligue +55 11 98765 4321 hoje", "Dev Jr - ligue [redigido] hoje"),
        ("Dev Jr - fone 1132654321", "Dev Jr - fone [redigido]"),
        ("Dev Jr - salário R$ 3000-4500 em 2027", "Dev Jr - salário R$ 3000-4500 em 2027"),
        ("Dev Jr - zap (11) 9 8765-4321", "Dev Jr - zap [redigido]"),
        ("Dev Jr - zap 11 9 8765 4321", "Dev Jr - zap [redigido]"),
        ("Dev Jr - zap 11.98765.4321", "Dev Jr - zap [redigido]"),
        ("Dev Jr na Empresa", "Dev Jr na Empresa"),
    ],
)
def test_redact_removes_personal_contacts(title: str, expected: str) -> None:
    assert redact(title) == expected
