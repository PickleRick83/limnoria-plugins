"""Offline unit conversion for temperature, distance, mass, and digital data."""

from dataclasses import dataclass
from decimal import Decimal, localcontext
import re

from supybot import callbacks, ircutils
from supybot.commands import optional, wrap


USAGE = "Use !convert 72 F to C, !convert 100 km to mi, or !convert units."
UNITS_HELP = (
    "Temperature: C F K | Distance: mm cm m km in ft yd mi nmi | "
    "Weight: mg g kg oz lb st t | Storage: B kB MB GB TB KiB MiB GiB TiB | "
    "Transfer: kbps Mbps Gbps kB/s MB/s GB/s MiB/s"
)
NUMBER = r"[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
EXPRESSION = re.compile(
    rf"^(?P<number>{NUMBER})\s*(?P<source>\S.*?)\s+(?:to|->)\s+(?P<target>\S.*?)$",
    re.IGNORECASE,
)
DIGITAL = re.compile(
    r"(?P<prefix>[kKmMgGtTpP][iI]?)?(?P<base>[bB]|bits?|bytes?)(?P<rate>/s|ps)?$"
)
PREFIXES = {"": 0, "k": 1, "m": 2, "g": 3, "t": 4, "p": 5}


@dataclass(frozen=True)
class Unit:
    family: str
    symbol: str
    factor: Decimal


LINEAR_UNITS = {}


def add_unit(family, symbol, factor, aliases):
    unit = Unit(family, symbol, Decimal(factor))
    for key in (symbol, *aliases):
        LINEAR_UNITS[key.casefold()] = unit


for symbol, factor, aliases in (
    ("mm", "0.001", ("millimeter", "millimeters", "millimetre", "millimetres")),
    ("cm", "0.01", ("centimeter", "centimeters", "centimetre", "centimetres")),
    ("m", "1", ("meter", "meters", "metre", "metres")),
    ("km", "1000", ("kilometer", "kilometers", "kilometre", "kilometres")),
    ("in", "0.0254", ("inch", "inches")),
    ("ft", "0.3048", ("foot", "feet")),
    ("yd", "0.9144", ("yard", "yards")),
    ("mi", "1609.344", ("mile", "miles")),
    ("nmi", "1852", ("nautical mile", "nautical miles")),
):
    add_unit("distance", symbol, factor, aliases)

for symbol, factor, aliases in (
    ("mg", "0.000001", ("milligram", "milligrams")),
    ("g", "0.001", ("gram", "grams")),
    ("kg", "1", ("kilogram", "kilograms")),
    ("oz", "0.028349523125", ("ounce", "ounces")),
    ("lb", "0.45359237", ("lbs", "pound", "pounds")),
    ("st", "6.35029318", ("stone",)),
    ("t", "1000", ("tonne", "tonnes", "metric ton", "metric tons")),
):
    add_unit("weight", symbol, factor, aliases)

for symbol, aliases in (
    ("°C", ("c", "celsius", "degc")),
    ("°F", ("f", "fahrenheit", "degf")),
    ("K", ("kelvin", "kelvins")),
):
    add_unit("temperature", symbol, "1", aliases)


def unit_for(text):
    if unit := LINEAR_UNITS.get(text.casefold()):
        return unit
    match = DIGITAL.fullmatch(text)
    if not match:
        raise ValueError(f"Unknown unit {text[:32]!r}. Use !convert units for examples.")
    prefix, base, rate = match.groups()
    prefix = (prefix or "").casefold()
    binary = prefix.endswith("i")
    power = PREFIXES[prefix[:1]]
    scale = (1024 if binary else 1000) ** power
    byte = base in {"B", "byte", "bytes"}
    display_prefix = prefix[:1].upper() + "i" if binary else {"k": "k"}.get(prefix, prefix.upper())
    symbol = display_prefix + ("B" if byte else "b")
    if rate:
        symbol += "/s" if byte or binary else "ps"
    return Unit("transfer rate" if rate else "storage", symbol, Decimal(scale * (8 if byte else 1)))


def convert_value(value, source, target):
    if source.family != target.family:
        raise ValueError(f"Cannot convert {source.family} to {target.family}.")
    if source == target:
        return value
    if source.family != "temperature":
        return value * source.factor / target.factor
    celsius = value
    if source.symbol == "°F":
        celsius = (value - 32) * 5 / 9
    elif source.symbol == "K":
        celsius = value - Decimal("273.15")
    if target.symbol == "°F":
        return celsius * 9 / 5 + 32
    if target.symbol == "K":
        return celsius + Decimal("273.15")
    return celsius


def display_amount(value, temperature):
    if not value:
        return "0"
    magnitude = abs(value)
    if magnitude >= Decimal("1e12") or magnitude < Decimal("0.0001"):
        mantissa, exponent = f"{value:.5E}".split("E")
        return f"{mantissa.rstrip('0').rstrip('.')}e{int(exponent):+d}"
    if magnitude < 1:
        decimals = 3 - magnitude.adjusted()
    else:
        decimals = 1 if temperature and value != value.quantize(Decimal("0.01")) else 2
    return f"{value:,.{decimals}f}".rstrip("0").rstrip(".")


class UnitConvert(callbacks.Plugin):
    """Convert units locally without a web service."""

    def convert(self, irc, msg, args, query):
        """<value> <unit> to <unit>

        Converts temperatures, distances, weights, storage sizes and transfer rates.
        """
        query = (query or "").strip()
        if query.casefold() == "units":
            irc.reply(UNITS_HELP)
            return
        match = EXPRESSION.fullmatch(query) if len(query) <= 140 else None
        if not match:
            irc.reply(USAGE)
            return
        amount, source_text, target_text = match.groups()
        try:
            if len(amount) > 40:
                raise ValueError("Use at most 40 characters for the number.")
            value = Decimal(amount.replace(",", ""))
            if not -100 <= value.adjusted() <= 100:
                raise ValueError("Use a number with an exponent within ±100.")
            source, target = unit_for(source_text), unit_for(target_text)
            with localcontext() as context:
                context.prec = 50
                result = convert_value(value, source, target)
                display = display_amount(result, source.family == "temperature")
        except (ValueError, ArithmeticError) as error:
            irc.reply(str(error))
            return
        exact = Decimal(display.replace(",", "")) == result
        comparison = "=" if exact else "≈"
        answer = ircutils.bold(ircutils.mircColor(f"{display} {target.symbol}", "teal"))
        irc.reply(f"{amount} {source.symbol} {comparison} {answer}")

    convert = wrap(convert, [optional("text")])


Class = UnitConvert
