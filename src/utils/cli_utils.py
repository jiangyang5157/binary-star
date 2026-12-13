"""Small shared CLI-argument helpers.

Extracted from the former ``pipeline_utils`` grab-bag.
"""
import argparse


def add_data_path_argument(parser: argparse.ArgumentParser, required: bool = False):
    """
    Standardizes the addition of the physical data path argument.
    Replaces legacy env_shortcut/data_root with unified --path/-p.
    """
    parser.add_argument(
        "-p", "--path",
        type=str,
        required=required,
        help="Physical data directory path (e.g., data/prod, data/backtest, my_dir)."
    )
