"""CSV, plain text, and a simple PDF for the list and the meal plan."""

import csv
import io
from pathlib import Path

from purecart.cart import daily_totals

_FONT_CANDIDATES = [
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
    Path("/usr/share/fonts/truetype/freefont/FreeSans.ttf"),
]


def _macro(card, name):
    value = getattr(card.macros, name, None)
    if value is None:
        return ""
    if name in {"calories", "sodium_mg"}:
        return f"{value:.0f}"
    return f"{value:.1f}"


def grocery_csv(grocery, plan=None) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "group",
            "product",
            "brand",
            "quantity",
            "reason",
            "score",
            "certified",
            "serving",
            "calories",
            "protein_g",
            "carbs_g",
            "fat_g",
            "fiber_g",
            "sugar_g",
            "sodium_mg",
            "macro_source",
            "data_source",
        ]
    )
    for card in grocery.items:
        writer.writerow(
            [
                card.group,
                card.name,
                card.brand,
                card.quantity,
                card.reason,
                card.score,
                "yes" if card.certified else "no",
                card.macros.serving,
                _macro(card, "calories"),
                _macro(card, "protein_g"),
                _macro(card, "carbs_g"),
                _macro(card, "fat_g"),
                _macro(card, "fiber_g"),
                _macro(card, "sugar_g"),
                _macro(card, "sodium_mg"),
                card.macros.source,
                card.data_source,
            ]
        )
    if plan is not None:
        by_id = {card.id: card for card in grocery.items}
        writer.writerow([])
        writer.writerow(["day", "slot", "product", "servings", "item_calories", "item_protein_g"])
        for day in plan.days:
            for slot in ("breakfast", "lunch", "dinner", "snacks"):
                for use in getattr(day, slot):
                    card = by_id.get(use.id)
                    calories = ""
                    protein = ""
                    name = use.id
                    if card is not None:
                        name = card.name
                        if card.macros.calories is not None:
                            calories = f"{card.macros.calories * use.servings:.0f}"
                        if card.macros.protein_g is not None:
                            protein = f"{card.macros.protein_g * use.servings:.1f}"
                    writer.writerow([day.title, slot, name, use.servings, calories, protein])
            totals = daily_totals(day, by_id)
            writer.writerow(
                [
                    day.title,
                    "total",
                    "",
                    "",
                    f"{totals.calories:.0f}",
                    f"{totals.protein_g:.1f}",
                ]
            )
    return buffer.getvalue()


def grocery_text(grocery, plan=None) -> str:
    lines = ["PureCart grocery list", ""]
    if grocery.intro:
        lines.append(grocery.intro)
        lines.append("")
    current = None
    for card in grocery.items:
        if card.group != current:
            current = card.group
            lines.append(current.capitalize())
        badge = "Certified" if card.certified else "Not certified"
        lines.append(
            f"- {card.name} ({card.brand}), {card.quantity} — score {card.score}, {badge}"
        )
        if card.reason:
            lines.append(f"  {card.reason}")
    if grocery.combos:
        lines.append("")
        lines.append("Meal combos")
        by_id = {card.id: card for card in grocery.items}
        for combo in grocery.combos:
            names = [by_id[item_id].name for item_id in combo.item_ids if item_id in by_id]
            lines.append(f"- {combo.name}: {', '.join(names)}")
            if combo.note:
                lines.append(f"  {combo.note}")
    if plan is not None and plan.days:
        lines.append("")
        lines.append("Meal plan")
        by_id = {card.id: card for card in grocery.items}
        for day in plan.days:
            totals = daily_totals(day, by_id)
            lines.append("")
            lines.append(f"{day.title} — {totals.calories:.0f} kcal, {totals.protein_g:.0f} g protein")
            for slot in ("breakfast", "lunch", "dinner", "snacks"):
                uses = getattr(day, slot)
                if not uses:
                    continue
                bits = []
                for use in uses:
                    card = by_id.get(use.id)
                    label = card.name if card else use.id
                    bits.append(f"{label} x {use.servings:g}")
                lines.append(f"  {slot}: {', '.join(bits)}")
    lines.append("")
    lines.append("Not medical advice.")
    return "\n".join(lines) + "\n"


def _pdf_text(value: str) -> str:
    return value.encode("latin-1", "replace").decode("latin-1")


def grocery_pdf(grocery, plan=None) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    font = "Helvetica"
    for path in _FONT_CANDIDATES:
        if path.exists():
            pdf.add_font("Body", "", str(path))
            font = "Body"
            break

    def write(text, size=11, height=6):
        pdf.set_font(font, size=size)
        pdf.multi_cell(0, height, _pdf_text(text) if font == "Helvetica" else text)
        pdf.ln(1)

    write("PureCart grocery list", size=16, height=8)
    if grocery.intro:
        write(grocery.intro)
    current = None
    for card in grocery.items:
        if card.group != current:
            current = card.group
            write(current.capitalize(), size=13, height=7)
        badge = "Certified" if card.certified else "not certified"
        write(f"{card.name} ({card.brand}) — {card.quantity}, score {card.score}, {badge}")
        if card.reason:
            write(card.reason, size=10, height=5)
    if plan is not None and plan.days:
        write("Meal plan", size=14, height=8)
        by_id = {card.id: card for card in grocery.items}
        for day in plan.days:
            totals = daily_totals(day, by_id)
            write(
                f"{day.title}: {totals.calories:.0f} kcal, {totals.protein_g:.0f} g protein, "
                f"{totals.carbs_g:.0f} g carbs, {totals.fat_g:.0f} g fat",
                size=12,
                height=6,
            )
            for slot in ("breakfast", "lunch", "dinner", "snacks"):
                uses = getattr(day, slot)
                if not uses:
                    continue
                bits = []
                for use in uses:
                    card = by_id.get(use.id)
                    label = card.name if card else use.id
                    bits.append(f"{label} x {use.servings:g}")
                write(f"{slot.capitalize()}: {', '.join(bits)}", size=10, height=5)
    write("Not medical advice.", size=9, height=5)
    output = pdf.output()
    return bytes(output)


def orders_text(result) -> str:
    lines = [f"PureCart at {result.restaurant}", "", result.note, ""]
    for index, card in enumerate(result.orders, start=1):
        lines.append(f"{index}. {card.name} — score {card.score}")
        if card.why:
            lines.append(f"   {card.why}")
        if card.tip:
            lines.append(f"   Tip: {card.tip}")
            if card.tip_delta:
                lines.append(f"   {card.tip_delta}")
    lines.append("")
    lines.append("Not medical advice.")
    return "\n".join(lines) + "\n"
