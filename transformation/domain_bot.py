from typing import Any, Dict

import pandas as pd


def bot_generate_previous_identifications(df: pd.DataFrame) -> pd.DataFrame:
    """Generates the previousIdentifications column by combining scientificName, identifiedBy and yearIdentified."""
    df = df.copy()

    def format_identification(row: pd.Series) -> str:
        scientific_name = row["scientificName"]
        if pd.isna(scientific_name) or not str(scientific_name).strip():
            return pd.NA

        parts = [str(scientific_name).strip()]
        identified_by = row["identifiedBy"]
        year_identified = row["yearIdentified"]

        if pd.notna(identified_by) and str(identified_by).strip():
            parts.append(str(identified_by).strip())
        if pd.notna(year_identified) and str(year_identified).strip():
            parts.append(f"[{str(year_identified).strip()}]")

        return " ".join(parts)

    df["previousIdentifications"] = df.apply(format_identification, axis=1)
    df = df[df["previousIdentifications"].notna()]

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
    """Generate synonyms and synonymsAuthor as lists."""
    df = df.copy()

    df = df.sort_values(["synonym_namnID"], ascending=[True])

    species = df["namn"].fillna("")
    author = df["auktor"].fillna("")

    df["synonyms"] = species
    df["synonymAuthor"] = (species + " " + author).str.strip()

    agg_dict: Dict[str, Any] = {
        col: "first"
        for col in df.columns
        if col not in ["synonym_namnID", "synonyms", "synonymAuthor", "katalogID"]
    }
    agg_dict["synonym_namnID"] = lambda x: x.tolist()
    agg_dict["synonyms"] = lambda x: x.tolist()
    agg_dict["synonymAuthor"] = lambda x: x.tolist()

    df2 = df.groupby("katalogID", as_index=False).agg(agg_dict)

    return df2


def bot_clean_synonyms(df: pd.DataFrame) -> pd.DataFrame:
    """Removes the scientificName and author from the synonyms list"""
    df = df.copy()

    def as_list(value: Any) -> list:
        if isinstance(value, (list, tuple)):
            return list(value)
        if isinstance(value, (str, bytes)):
            return [value]
        try:
            return list(value)
        except TypeError:
            return [] if pd.isna(value) else [value]

    def remove_scientific_name(row: pd.Series) -> pd.Series:
        namn_ids = as_list(row["synonym_namnID"])
        synonyms = as_list(row["synonyms"])
        authors = as_list(row["synonymAuthor"])

        # The katalognamnsID is the ID of the current row's scientific name.
        # We want to remove this from the synonyms and authors lists.
        # The position of the katalognamnsID in the synonym_namnID list corresponds to the
        # position in the synonyms and authors lists.
        catalog_id = row["katalognamnsID"]
        position = next(
            (
                index
                for index, synonym_id in enumerate(namn_ids)
                if pd.notna(synonym_id) and synonym_id == catalog_id
            ),
            None,
        )

        if position is not None:
            if position < len(synonyms):
                synonyms.pop(position)
            if position < len(authors):
                authors.pop(position)

        return pd.Series({"synonyms": synonyms, "synonymAuthor": authors})

    df[["synonyms", "synonymAuthor"]] = df.apply(remove_scientific_name, axis=1)

    return df
