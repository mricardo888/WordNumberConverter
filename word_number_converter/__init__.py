"""Zero-dependency, bidirectional multi-language word/number converter for Python and AI agents."""

from .agent_tools import execute_tool, get_tool_definitions
from .core import (
    ConversionResult,
    WordNumberConverter,
    chinese_to_number,
    convert,
    convert_batch,
    convert_detailed,
    detect_language,
    get_capabilities,
    number_to_chinese,
    number_to_roman,
    number_to_words,
    roman_to_number,
    supported_languages,
    words_to_number,
)
from .text import ExtractedNumber, extract_numbers, replace_numbers_in_text

__version__ = "0.2.0"

__all__ = [
    "__version__",
    "WordNumberConverter",
    "ConversionResult",
    "ExtractedNumber",
    "number_to_words",
    "words_to_number",
    "convert",
    "convert_detailed",
    "convert_batch",
    "number_to_roman",
    "roman_to_number",
    "number_to_chinese",
    "chinese_to_number",
    "detect_language",
    "extract_numbers",
    "replace_numbers_in_text",
    "supported_languages",
    "get_capabilities",
    "get_tool_definitions",
    "execute_tool",
]