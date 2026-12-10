"""Canonical 66-book metadata and spoken chapter intro helpers for BSB."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BookMeta:
    """Metadata for a canonical Bible book."""

    number: int
    code: str
    name: str
    spoken_name: str
    usfm_filename: str

    @property
    def folder_name(self) -> str:
        """Return zero-padded folder name, e.g. '01_GEN'."""
        return f"{self.number:02d}_{self.code}"

    def chapter_filename_stem(self, chapter: int) -> str:
        """Return chapter filename stem, e.g. '01_GEN_001'."""
        return f"{self.folder_name}_{chapter:03d}"

    def chapter_intro_text(self, chapter: int) -> str:
        """Return spoken chapter announcement text."""
        if self.code == "PSA":
            return f"Psalm {chapter}."
        return f"{self.spoken_name}, chapter {chapter}."


CANONICAL_BOOKS: tuple[BookMeta, ...] = (
    BookMeta(1, "GEN", "Genesis", "Genesis", "GEN.usfm"),
    BookMeta(2, "EXO", "Exodus", "Exodus", "EXO.usfm"),
    BookMeta(3, "LEV", "Leviticus", "Leviticus", "LEV.usfm"),
    BookMeta(4, "NUM", "Numbers", "Numbers", "NUM.usfm"),
    BookMeta(5, "DEU", "Deuteronomy", "Deuteronomy", "DEU.usfm"),
    BookMeta(6, "JOS", "Joshua", "Joshua", "JOS.usfm"),
    BookMeta(7, "JDG", "Judges", "Judges", "JDG.usfm"),
    BookMeta(8, "RUT", "Ruth", "Ruth", "RUT.usfm"),
    BookMeta(9, "1SA", "1 Samuel", "First Samuel", "1SA.usfm"),
    BookMeta(10, "2SA", "2 Samuel", "Second Samuel", "2SA.usfm"),
    BookMeta(11, "1KI", "1 Kings", "First Kings", "1KI.usfm"),
    BookMeta(12, "2KI", "2 Kings", "Second Kings", "2KI.usfm"),
    BookMeta(13, "1CH", "1 Chronicles", "First Chronicles", "1CH.usfm"),
    BookMeta(14, "2CH", "2 Chronicles", "Second Chronicles", "2CH.usfm"),
    BookMeta(15, "EZR", "Ezra", "Ezra", "EZR.usfm"),
    BookMeta(16, "NEH", "Nehemiah", "Nehemiah", "NEH.usfm"),
    BookMeta(17, "EST", "Esther", "Esther", "EST.usfm"),
    BookMeta(18, "JOB", "Job", "Job", "JOB.usfm"),
    BookMeta(19, "PSA", "Psalms", "Psalms", "PSA.usfm"),
    BookMeta(20, "PRO", "Proverbs", "Proverbs", "PRO.usfm"),
    BookMeta(21, "ECC", "Ecclesiastes", "Ecclesiastes", "ECC.usfm"),
    BookMeta(22, "SNG", "Song of Solomon", "Song of Solomon", "SNG.usfm"),
    BookMeta(23, "ISA", "Isaiah", "Isaiah", "ISA.usfm"),
    BookMeta(24, "JER", "Jeremiah", "Jeremiah", "JER.usfm"),
    BookMeta(25, "LAM", "Lamentations", "Lamentations", "LAM.usfm"),
    BookMeta(26, "EZK", "Ezekiel", "Ezekiel", "EZK.usfm"),
    BookMeta(27, "DAN", "Daniel", "Daniel", "DAN.usfm"),
    BookMeta(28, "HOS", "Hosea", "Hosea", "HOS.usfm"),
    BookMeta(29, "JOL", "Joel", "Joel", "JOL.usfm"),
    BookMeta(30, "AMO", "Amos", "Amos", "AMO.usfm"),
    BookMeta(31, "OBA", "Obadiah", "Obadiah", "OBA.usfm"),
    BookMeta(32, "JON", "Jonah", "Jonah", "JON.usfm"),
    BookMeta(33, "MIC", "Micah", "Micah", "MIC.usfm"),
    BookMeta(34, "NAM", "Nahum", "Nahum", "NAM.usfm"),
    BookMeta(35, "HAB", "Habakkuk", "Habakkuk", "HAB.usfm"),
    BookMeta(36, "ZEP", "Zephaniah", "Zephaniah", "ZEP.usfm"),
    BookMeta(37, "HAG", "Haggai", "Haggai", "HAG.usfm"),
    BookMeta(38, "ZEC", "Zechariah", "Zechariah", "ZEC.usfm"),
    BookMeta(39, "MAL", "Malachi", "Malachi", "MAL.usfm"),
    BookMeta(40, "MAT", "Matthew", "Matthew", "MAT.usfm"),
    BookMeta(41, "MRK", "Mark", "Mark", "MRK.usfm"),
    BookMeta(42, "LUK", "Luke", "Luke", "LUK.usfm"),
    BookMeta(43, "JHN", "John", "John", "JHN.usfm"),
    BookMeta(44, "ACT", "Acts", "Acts", "ACT.usfm"),
    BookMeta(45, "ROM", "Romans", "Romans", "ROM.usfm"),
    BookMeta(46, "1CO", "1 Corinthians", "First Corinthians", "1CO.usfm"),
    BookMeta(47, "2CO", "2 Corinthians", "Second Corinthians", "2CO.usfm"),
    BookMeta(48, "GAL", "Galatians", "Galatians", "GAL.usfm"),
    BookMeta(49, "EPH", "Ephesians", "Ephesians", "EPH.usfm"),
    BookMeta(50, "PHP", "Philippians", "Philippians", "PHP.usfm"),
    BookMeta(51, "COL", "Colossians", "Colossians", "COL.usfm"),
    BookMeta(52, "1TH", "1 Thessalonians", "First Thessalonians", "1TH.usfm"),
    BookMeta(53, "2TH", "2 Thessalonians", "Second Thessalonians", "2TH.usfm"),
    BookMeta(54, "1TI", "1 Timothy", "First Timothy", "1TI.usfm"),
    BookMeta(55, "2TI", "2 Timothy", "Second Timothy", "2TI.usfm"),
    BookMeta(56, "TIT", "Titus", "Titus", "TIT.usfm"),
    BookMeta(57, "PHM", "Philemon", "Philemon", "PHM.usfm"),
    BookMeta(58, "HEB", "Hebrews", "Hebrews", "HEB.usfm"),
    BookMeta(59, "JAS", "James", "James", "JAS.usfm"),
    BookMeta(60, "1PE", "1 Peter", "First Peter", "1PE.usfm"),
    BookMeta(61, "2PE", "2 Peter", "Second Peter", "2PE.usfm"),
    BookMeta(62, "1JN", "1 John", "First John", "1JN.usfm"),
    BookMeta(63, "2JN", "2 John", "Second John", "2JN.usfm"),
    BookMeta(64, "3JN", "3 John", "Third John", "3JN.usfm"),
    BookMeta(65, "JUD", "Jude", "Jude", "JUD.usfm"),
    BookMeta(66, "REV", "Revelation", "Revelation", "REV.usfm"),
)

BOOKS_BY_CODE: dict[str, BookMeta] = {b.code: b for b in CANONICAL_BOOKS}
