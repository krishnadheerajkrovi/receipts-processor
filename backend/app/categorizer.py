import pandas as pd
import os
from typing import List, Dict

class Categorizer:
    def __init__(self, csv_path: str = None):
        self.csv_path = csv_path or os.getenv("CATEGORIES_PATH", "/data/categories.csv")
        self.df = pd.read_csv(self.csv_path)
        # normalize keywords to lowercase
        self.df['keyword'] = self.df['keyword'].astype(str).str.lower()
        # map keyword -> category
        self.map = {}
        for _, row in self.df.iterrows():
            kw = row['keyword'].strip().lower()
            cat = row['category'].strip()
            if kw:
                self.map[kw] = cat

    def categorize_text(self, text: str) -> List[str]:
        found = set()
        lower = (text or "").lower()
        for kw, cat in self.map.items():
            if kw in lower:
                found.add(cat)
        if not found:
            return ["Uncategorized"]
        return list(found)

    def categorize_line_items(self, lines: List[str]) -> Dict[str, str]:
        # returns mapping line -> category (first match)
        mapping = {}
        for line in lines:
            l = line.lower()
            matched = None
            for kw, cat in self.map.items():
                if kw in l:
                    matched = cat
                    break
            mapping[line] = matched or "Uncategorized"
        return mapping
