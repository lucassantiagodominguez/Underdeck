from commander_builder.collection import parse_csv, parse_text


def test_text_list():
    c = parse_text("Commander\n1 Sol Ring (C21) 263\n2x Island\nArcane Signet *F*\n")
    assert c["Sol Ring"] == 1 and c["Island"] == 2 and c["Arcane Signet"] == 1


def test_deckbox_csv():
    c = parse_csv("Count,Tradelist Count,Name,Edition\n2,0,Sol Ring,Commander 2021\n1,0,\"Kodama of the East Tree\",X\n")
    assert c["Sol Ring"] == 2 and c["Kodama of the East Tree"] == 1


def test_archidekt_csv():
    c = parse_csv("Quantity,Name,Finish,Edition Code\n3,Lightning Bolt,Normal,m10\n")
    assert c["Lightning Bolt"] == 3
