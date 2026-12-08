from typing import Any, Dict

import pandas as pd


def bot_generate_previous_identifications(df: pd.DataFrame) -> pd.DataFrame:
    """Generates the previousIdentifications column by combining scientificName, identifiedBy and yearIdentified."""
    df = df.copy()

    def format_identification(row: pd.Series) -> str:
        scientific_name = row["scientificName"]
        if pd.isna(scientific_name) or not str(scientific_name).strip():
            return ""

        parts = [str(scientific_name).strip()]
        identified_by = row["identifiedBy"]
        year_identified = row["yearIdentified"]

        if pd.notna(identified_by) and str(identified_by).strip():
            parts.append(str(identified_by).strip())
        if pd.notna(year_identified) and str(year_identified).strip():
            parts.append(f"[{str(year_identified).strip()}]")

        return " ".join(parts)

    df["previousIdentifications"] = df.apply(format_identification, axis=1)

    return df


def bot_generate_associated_media(df: pd.DataFrame) -> pd.DataFrame:
    """Generates the associatedMedia column by combining image-related information."""
    df = df.copy()

    def format_associatedMedia(row: pd.Series) -> str:
        parts = [str(row["creator"]).strip(),
                 f"[{str(row["identifier"]).strip()}]"]
        return " ".join(parts)

    df["associatedMedia"] = df.apply(format_associatedMedia, axis=1)

    return df


def bot_generate_synonyms(df: pd.DataFrame) -> pd.DataFrame:
    """Generate synonym information."""
    df = df.copy()

    df = df.sort_values(["isCurrent", "namnID"], ascending=[False, True])

    species = df["scientificName"].fillna("")
    author = df["scientificNameAuthorship"].fillna("")
    is_not_current = df["isCurrent"].eq(0)

    df["synonyms"] = species.where(is_not_current, pd.NA)
    df["synonymAuthor"] = (species + " " + author).str.strip().where(is_not_current, pd.NA)

    agg_dict: Dict[str, Any] = {
        col: "first"
        for col in df.columns
        if col not in ["synonyms", "synonymAuthor", "katalogID"]
    }
    agg_dict["synonyms"] = lambda x: x.dropna().tolist()
    agg_dict["synonymAuthor"] = lambda x: x.dropna().tolist()

    df2 = df.groupby("katalogID", as_index=False).agg(agg_dict)

    return df2
