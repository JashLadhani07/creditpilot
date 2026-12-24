from pathlib import Path
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent


def make():
    for name, a, b in [("sample_month1", 75000, 20000), ("sample_month2", 60000, 20000)]:
        c = canvas.Canvas(str(HERE / f"{name}.pdf"))
        rows = ["SYNTHETIC SAMPLE REPORT - NOT REAL DATA",
                f"card | Card A | active | 100000 | {a} | 0 | 3000",
                f"card | Card B | active | 100000 | {b} | 0 | 1000",
                "loan | Personal Loan | active | - | 180000 | 0 | 8000", "enquiry | Example Bank"]
        for i, row in enumerate(rows):
            c.drawString(50, 780 - 20 * i, row)
        c.save()

    # A fuller synthetic borrower for demos: an overdue card, two utilisation problems and a loan.
    for name, rows in [("demo_month1", ["card | Travel Card | active | 100000 | 78000 | 0 | 3900 | 42",
                                        "card | Shopping Card | overdue | 50000 | 41000 | 4500 | 4500 | 39",
                                        "loan | Personal Loan | active | - | 180000 | 0 | 8000 | 16", "enquiry | Example Bank"]),
                       ("demo_month2", ["card | Travel Card | active | 100000 | 61000 | 0 | 3100 | 42",
                                        "card | Shopping Card | active | 50000 | 24000 | 0 | 1200 | 39",
                                        "loan | Personal Loan | active | - | 174000 | 0 | 8000 | 16", "enquiry | Example Bank"])]:
        c = canvas.Canvas(str(HERE / f"{name}.pdf"))
        for i, row in enumerate(["SYNTHETIC SAMPLE REPORT - NOT REAL DATA", *rows]):
            c.drawString(50, 780 - 20 * i, row)
        c.save()


def path_of(name):
    path = HERE / f"{name}.pdf"
    if not path.exists():
        make()
    return path


if __name__ == "__main__":
    make()
