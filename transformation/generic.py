import json
import logging
import re
from itertools import chain
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from fuzzywuzzy import fuzz


def clean_whitespace(df: pd.DataFrame) -> pd.DataFrame:
    """Cleans whitespace from all string columns in the DataFrame."""
    df = df.copy()
    try:
        string_columns = df.select_dtypes(include=["object"]).columns
        df[string_columns] = df[string_columns].apply(
            lambda x: x.map(
                lambda value: re.sub(r"\s+", " ", value.strip())
                if isinstance(value, str)
                else value
            )
        )
        logging.info(f"Whitespace cleaning applied to columns: {list(string_columns)}")
        return df
    except Exception as e:
        logging.exception(f"An error occurred during clean_whitespace: {e}")
        raise


def erase_whitespace_only(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Replace strings containing only whitespace with missing values."""
    df = df.copy()
    if column in df.columns:
        whitespace_only = df[column].map(
            lambda value: isinstance(value, str) and value.isspace()
        )
        df.loc[whitespace_only, column] = np.nan

    return df


def addprefix(df: pd.DataFrame, target_column: str, prefix: str) -> pd.DataFrame:
    """Prepends a prefix to non-empty values in a target column."""
    df = df.copy()
    try:
        if target_column not in df.columns:
            logging.warning(
                f"Column '{target_column}' not found in addprefix. Skipping."
            )
            return df

        mask = df[target_column].notna() & (df[target_column] != "")
        df.loc[mask, target_column] = prefix + df.loc[mask, target_column].astype(str)

        logging.info(f"addprefix transformation on column '{target_column}' completed.")
        return df
    except Exception as e:
        logging.exception(
            f"An error occurred in addprefix for column '{target_column}': {e}"
        )
        raise


def drop_columns(df: pd.DataFrame, columns_to_drop: List[str]) -> pd.DataFrame:
    """Drops specified columns from the DataFrame if they exist."""
    df = df.copy()
    existing_columns_to_drop = [col for col in columns_to_drop if col in df.columns]

    if not existing_columns_to_drop:
        logging.info("No columns to drop or none of the specified columns exist.")
        return df

    try:
        df = df.drop(columns=existing_columns_to_drop)
        logging.info(f"Dropped columns: {existing_columns_to_drop}")
        return df
    except Exception as e:
        logging.exception(f"An unexpected error occurred in drop_columns: {e}")
        raise


def drop_unmapped_columns(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """Drops columns specified in the 'unmapped' key of the configuration."""
    unmapped_columns = config.get("unmapped", [])
    if not unmapped_columns:
        logging.info("No 'unmapped' columns specified in config to drop.")
        return df

    logging.info("Applying drop_unmapped_columns transformation.")
    return drop_columns(df, unmapped_columns)


def drop_duplicate_rows(df: pd.DataFrame, config: Dict[str, Any]) -> pd.DataFrame:
    """Removes duplicate rows based on the primary key column from the config."""
    try:
        load_config = config.get("load", {})
        pk_column = load_config.get("database_table_pk_column")
        if not pk_column:
            raise ValueError("Primary key column not specified in load config.")
        if pk_column not in df.columns:
            raise ValueError(
                f"Primary key column '{pk_column}' not found in DataFrame."
            )

        initial_rows = len(df)
        df = df.drop_duplicates(subset=pk_column, keep="first")
        rows_dropped = initial_rows - len(df)

        logging.info(
            f"Dropped {rows_dropped} duplicate rows based on primary key '{pk_column}'."
        )
        return df
    except (ValueError, KeyError) as e:
        logging.error(f"Error in drop_duplicate_rows: {e}")
        raise


def filter_by_string_match(
    df: pd.DataFrame, column: str, string: str, keep_matches: bool = True
) -> pd.DataFrame:
    """Filters rows based on string match in a column."""
    df = df.copy()
    if column not in df.columns:
        logging.warning(f"Column '{column}' not found. Skipping filter.")
        return df

    initial_rows = len(df)
    mask = df[column].str.contains(string, na=False)

    if keep_matches:
        filtered_df = df[mask]
        action = "Selected"
        count = len(filtered_df)
    else:
        filtered_df = df[~mask]
        action = "Dropped"
        count = initial_rows - len(filtered_df)

    logging.info(f"{action} {count} rows where '{column}' contains '{string}'.")
    return filtered_df


def drop_matched_string(
    df: pd.DataFrame, column_to_check: str, string_to_match: str
) -> pd.DataFrame:
    """Drops rows where the specified column contains the given string."""
    return filter_by_string_match(
        df, column_to_check, string_to_match, keep_matches=False
    )


def select_matched_string(
    df: pd.DataFrame, column_to_check: str, string_to_match: str
) -> pd.DataFrame:
    """Filters a DataFrame to include only rows where a column contains a string."""
    return filter_by_string_match(
        df, column_to_check, string_to_match, keep_matches=True
    )


def create_dynamicproperties(
    df: pd.DataFrame, list_of_columns: List[str]
) -> pd.DataFrame:
    """Adds a 'dynamicProperties' column with JSON payloads from selected columns."""

    def build_row_properties(row: pd.Series) -> str:
        properties = {}
        for col in list_of_columns:
            value = row.get(col, None)
            if pd.notnull(value) and value != "":
                properties[col] = value
        return json.dumps(properties, ensure_ascii=False, separators=(",", ":"))

    df = df.copy()
    df["dynamicProperties"] = df.apply(build_row_properties, axis=1)
    return df


def trim_value(df: pd.DataFrame, column: str, value: str, from_start: bool = True, from_end: bool = True) -> pd.DataFrame:
    """Trims occurrences of a specific value from the start and end of each string."""
    df = df.copy()
    if not isinstance(df, pd.DataFrame):
        raise TypeError("The first argument must be a pandas DataFrame.")
    if column not in df.columns:
        raise ValueError(
            f"The specified column '{column}' does not exist in the DataFrame."
        )

    if not from_start and not from_end:
        return df

    df[column] = df[column].astype("string")
    escaped_value = re.escape(value)
    if from_start and not from_end:
        pattern = rf"^\s*{escaped_value}+\s*"
    elif from_end and not from_start:
        pattern = rf"\s*{escaped_value}+\s*$"
    else:  # both start and end
        pattern = rf"^\s*{escaped_value}+\s*|\s*{escaped_value}+\s*$"

    df[column] = df[column].replace(pattern, "", regex=True)

    logging.info(
        f"Cleaning column '{column}' of extra '{value}' completed successfully."
    )
    return df


def drop_empty_rows(df: pd.DataFrame, column_to_check: str) -> pd.DataFrame:
    """Drops rows where the specified column is empty or null."""
    df = df.copy()
    if column_to_check not in df.columns:
        logging.warning(
            f"Column '{column_to_check}' not found for drop_empty_rows. Skipping."
        )
        return df

    initial_rows = len(df)
    mask_to_drop = df[column_to_check].isna() | (df[column_to_check] == "")
    df_cleaned = df[~mask_to_drop]
    rows_dropped = initial_rows - len(df_cleaned)

    logging.info(
        f"Dropped {rows_dropped} rows where '{column_to_check}' is null or empty."
    )

    return df_cleaned


def replace_values(
    df: pd.DataFrame, columns_to_replace: Any, to_replace: str, value: str = "", stringReplace: bool = False
) -> pd.DataFrame:
    """
    Replace occurrences of a specified string in one or more columns of a DataFrame.
    """
    df = df.copy()
    try:
        if isinstance(columns_to_replace, str):
            columns_to_replace = [columns_to_replace]

        for column in columns_to_replace:
            if column in df.columns:
                if stringReplace:
                    df[column] = df[column].str.replace(to_replace, value)
                else:
                    df[column] = df[column].replace(to_replace, value)
                df[column] = df[column].replace({np.nan: value})
            else:
                raise ValueError(f"Column '{column}' does not exist in the DataFrame.")

        logging.info(
            f"Cleaning string '{to_replace}' from columns '{columns_to_replace}' transformation completed successfully."
        )
        return df
    except Exception as e:
        logging.exception(f"An error occurred in replace_values: {e}")
        raise


def duplicate_column(
    df: pd.DataFrame, source_column: str, target_column: str
) -> pd.DataFrame:
    """Duplicates values from a specified column into a target column."""
    df = df.copy()
    if source_column not in df.columns:
        logging.warning(f"Column '{source_column}' not found. Skipping filter.")
        return df

    df[target_column] = df[source_column]
    return df


def merge_columns(
    df: pd.DataFrame, firstcolumn: str, secondcolumn: str, targetcolumn: str
) -> pd.DataFrame:
    """Merges values from two specified columns into a target column."""
    df = df.copy()
    if not isinstance(df, pd.DataFrame):
        raise TypeError("Expected df to be a pandas DataFrame.")
    if (
        not isinstance(firstcolumn, str)
        or not isinstance(secondcolumn, str)
        or not isinstance(targetcolumn, str)
    ):
        raise TypeError("Column names must be strings.")

    for col in [firstcolumn, secondcolumn]:
        if col not in df.columns:
            raise KeyError(f"Column '{col}' not found in DataFrame.")

    s1 = df[firstcolumn].fillna("").astype(str)
    s2 = df[secondcolumn].fillna("").astype(str)
    df[targetcolumn] = (s1 + " " + s2).str.strip()

    mask_exact = s1 == s2
    df.loc[mask_exact, targetcolumn] = s1[mask_exact]

    mask_fuzzy_check = ~mask_exact
    if mask_fuzzy_check.any():
        s1_sub = s1[mask_fuzzy_check]
        s2_sub = s2[mask_fuzzy_check]
        ratios = [fuzz.ratio(a, b) for a, b in zip(s1_sub, s2_sub)]
        indices_to_update = s1_sub.index[np.array(ratios) >= 80]

        if not indices_to_update.empty:
            df.loc[indices_to_update, targetcolumn] = s2.loc[indices_to_update]

    return df


def join_columns(
    df: pd.DataFrame, firstcolumn: str, secondcolumn: str, targetcolumn: str, delimiter: str = " ",
    require_both: bool = True
) -> pd.DataFrame:
    """Joins values from two specified columns into a target column."""
    df = df.copy()

    for col in [firstcolumn, secondcolumn]:
        if col not in df.columns:
            raise KeyError(f"Column '{col}' not found in DataFrame.")

    s1 = df[firstcolumn].fillna("").astype(str)
    s2 = df[secondcolumn].fillna("").astype(str)

    both_non_empty = s1.ne("") & s2.ne("")
    fallback_value = "" if require_both else s1.where(s1.ne(""), s2)
    joined = (s1 + delimiter + s2).where(both_non_empty, fallback_value)
    df[targetcolumn] = joined.str.strip()

    return df


def columns_to_list(df: pd.DataFrame, columns: list[str], targetcolumn: str) -> pd.DataFrame:
    """Copies values from the specified columns into a target column as a list."""
    df = df.copy()

    if not columns:
        raise ValueError("At least one column name must be provided.")

    for col in columns:
        if col not in df.columns:
            raise KeyError(f"Column '{col}' not found in DataFrame.")

    column_values = [df[col].fillna("").astype(str).str.strip() for col in columns]
    df[targetcolumn] = [
        [value for value in row if value]
        for row in zip(*column_values)
    ]

    return df


def split_and_explode(df: pd.DataFrame, column: str, delimiter: str) -> pd.DataFrame:
    """Splits a column by delimiter and explodes the resulting list values."""
    df = df.copy()
    if column not in df.columns:
        raise ValueError(f"Column '{column}' not found in the DataFrame.")

    df[column] = df[column].astype("string").str.split(delimiter)
    exploded_df = df.explode(column)
    exploded_df[column] = exploded_df[column].str.strip()
    final_df = exploded_df.reset_index(drop=True)

    logging.info(f"Exploded column '{column}' using delimiter '{delimiter}'.")
    return final_df


def split(df: pd.DataFrame, column: str, delimiter: str) -> pd.DataFrame:
    """Splits a column into a list by delimiter."""
    df = df.copy()
    if column not in df.columns:
        raise ValueError(f"Column '{column}' not found in the DataFrame.")

    df[column] = df[column].astype("string").str.split(delimiter).map(
        lambda values: [value.strip() for value in values] if isinstance(values, list) else values
    )

    return df


def split_to_columns(df: pd.DataFrame, column: str, delimiter: str) -> pd.DataFrame:
    """Splits a column into several columns by delimiter."""
    df = df.copy()

    if column not in df.columns:
        raise ValueError(f"Column '{column}' not found in the DataFrame.")

    split_columns = df[column].astype("string").str.split(delimiter, expand=True)
    split_columns = split_columns.apply(lambda values: values.str.strip())
    split_columns.columns = [f"{column}_{index}" for index in range(1, len(split_columns.columns) + 1)]
    df[split_columns.columns] = split_columns

    return df


def group_by_and_aggregate(df: pd.DataFrame, group_by_column: str, aggregate_column: str,
                           as_list: bool = True) -> pd.DataFrame:
    """Groups by the group_by_column and aggregates the values of the aggregate_column into a flat list"""
    df = df.copy()

    for col in [group_by_column, aggregate_column]:
        if col not in df.columns:
            raise KeyError(f"Column '{col}' not found in DataFrame.")

    df = (
        df.groupby(group_by_column, as_index=False)[aggregate_column]
          .agg(lambda value: list(chain.from_iterable(value) if as_list else value))
    )

    return df


def add_column(df: pd.DataFrame, column: str, value: Any) -> pd.DataFrame:
    """Adds a column with a default value"""
    df = df.copy()

    df[column] = value

    return df
