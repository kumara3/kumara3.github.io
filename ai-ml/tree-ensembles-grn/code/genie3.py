#!/usr/bin/env python3
"""GENIE3-style Random Forests with Pydantic v2 input validation.

Install: pip install 'pydantic' numpy pandas scikit-learn joblib
Rows represent samples; columns represent genes. Apply appropriate expression
normalization/log transformation before PrepareSample's gene-wise scaling.
Scores are average raw SSE reductions, not probabilities. This follows the
paper's RF approach but does not promise bit-for-bit original GENIE3 output.
"""
from typing import Annotated, Literal
from pathlib import Path
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from sklearn.tree import plot_tree

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from pydantic import (
    BaseModel, ConfigDict, Field, PrivateAttr, StrictBool, StrictInt,
    field_validator, model_validator,
)
from sklearn.tree import DecisionTreeRegressor
import argparse


PositiveInt = Annotated[StrictInt, Field(gt=0)]
Seed = Annotated[StrictInt, Field(ge=0)]


def _numeric_expression(expression: pd.DataFrame) -> pd.DataFrame:
    """Validate labels and numeric contents; return an independent float copy."""
    if not expression.columns.is_unique:
        raise ValueError("Gene column names must be unique.")
    if not all(isinstance(gene, str) and gene for gene in expression.columns):
        raise ValueError("Gene column names must be nonempty strings.")
    if expression.shape[0] < 2 or expression.shape[1] < 2:
        raise ValueError("At least two samples and two genes are required.")
    if any(pd.api.types.is_complex_dtype(dtype) for dtype in expression.dtypes):
        raise ValueError("Expression values must be real numbers.")
    try:
        expression = expression.apply(pd.to_numeric, errors="raise").astype(float)
    except (TypeError, ValueError) as error:
        raise ValueError("Expression values must be numeric.") from error
    if not np.isfinite(expression.to_numpy()).all():
        raise ValueError("Expression values must not contain NaN or infinity.")
    return expression


class BaseClass(BaseModel):
    model_config = ConfigDict(
        arbitrary_types_allowed=True,  # Permit pandas DataFrame fields.
        extra="forbid",               # Catch misspelled parameter names.
        validate_default=True,
        frozen=True,                  # Configuration is fixed after creation.
    )


class PrepareSample(BaseClass):
    gene_expr_matrix: pd.DataFrame | Path
    genes_are_rows: StrictBool = False
    sep: str = "\t"

    def prepare_matrix(self) -> pd.DataFrame:
        """Read, orient, remove constant genes, and scale each gene once."""
        if isinstance(self.gene_expr_matrix, pd.DataFrame):
            expression = self.gene_expr_matrix.copy()
        else:
            expression = pd.read_csv(
                self.gene_expr_matrix, sep=self.sep, index_col=0, header=0,
            )
        if self.genes_are_rows:
            expression = expression.T
        expression = _numeric_expression(expression)

        gene_sd = expression.std(axis=0, ddof=0)
        variable_genes = gene_sd > 0
        expression = expression.loc[:, variable_genes]
        if expression.shape[1] < 2:
            raise ValueError("At least two nonconstant genes must remain.")
        scaled = expression.div(gene_sd.loc[variable_genes], axis="columns")
        if not np.isfinite(scaled.to_numpy()).all():
            raise ValueError("Scaling failed; check the numerical range of the data.")
        return scaled


class Bootstrap(BaseClass):
    seed: Seed = 42
    _rng: np.random.Generator = PrivateAttr()

    def model_post_init(self, __context) -> None:
        # Pydantic initializes and validates fields before this hook runs.
        self._rng = np.random.default_rng(self.seed)

    def get_random_indices(self, n_samples: PositiveInt) -> np.ndarray:
        # Methods do not automatically inherit Pydantic field validation.
        if isinstance(n_samples, bool) or not isinstance(n_samples, int) or n_samples < 1:
            raise ValueError("n_samples must be a positive integer.")
        return self._rng.choice(n_samples, size=n_samples, replace=True)

    def get_random_sampling(self, expr_matrix: pd.DataFrame) -> pd.DataFrame:
        if not isinstance(expr_matrix, pd.DataFrame):
            raise TypeError("expr_matrix must be a pandas DataFrame.")
        indices = self.get_random_indices(len(expr_matrix))
        return expr_matrix.iloc[indices].copy()


class RegulatoryNetwork(BaseClass):
    gene_expression: pd.DataFrame
    genes: list[str] | None = None
    n_trees: PositiveInt = 1000
    regulators: Literal["all"] | list[str] = "all"
    tree_method: Literal["RF"] = "RF"
    K: Literal["sqrt", "all"] | PositiveInt = "sqrt" 
    nthread: StrictInt = 1
    seed: Seed = 42
    show_progress: StrictBool = True
    plot_target: str | None = None
    plot_dir: Path = Path("tree_plots")
    plot_max_depth: PositiveInt = 3

    @field_validator("gene_expression")
    @classmethod
    def validate_expression(cls, expression: pd.DataFrame) -> pd.DataFrame:
        expression = _numeric_expression(expression)
        if (expression.std(axis=0, ddof=0) == 0).any():
            raise ValueError("Remove constant genes using PrepareSample first.")
        return expression

    @field_validator("nthread")
    @classmethod
    def validate_threads(cls, value: int) -> int:
        if value != -1 and value < 1:
            raise ValueError("nthread must be -1 or a positive integer.")
        return value

    @model_validator(mode="after")
    def validate_gene_lists(self):
        available = set(self.gene_expression.columns)
        genes = self.gene_expression.columns.tolist() if self.genes is None else self.genes
        if len(genes) < 2 or len(set(genes)) != len(genes):
            raise ValueError("genes must contain at least two unique gene names.")
        if set(genes) - available:
            raise ValueError(f"Unknown genes: {set(genes) - available}")
        if isinstance(self.regulators, list):
            if not self.regulators or len(set(self.regulators)) != len(self.regulators):
                raise ValueError("regulators must be a nonempty list of unique genes.")
            if set(self.regulators) - set(genes):
                raise ValueError("All regulators must be present in genes.")
        if self.plot_target is not None and self.plot_target not in genes:
            raise ValueError("plot_target must be present in genes.")
        # Validate fixed K for every target before fitting any trees.
        allowed = set(genes if self.regulators == "all" else self.regulators)
        if self.plot_target is not None and not (allowed - {self.plot_target}):
            raise ValueError("plot_target must have at least one regulator predictor.")
        for target in genes:
            count = len(allowed - {target})
            if count and isinstance(self.K, int) and self.K > count:
                raise ValueError(f"K={self.K} exceeds {count} predictors for {target}.")
        return self

    def genie3_algorithm(self) -> pd.DataFrame:
        """Return a score matrix: regulator rows, target columns, zero diagonal."""
        genes = self.gene_expression.columns.tolist() if self.genes is None else self.genes
        allowed = set(genes if self.regulators == "all" else self.regulators)
        weights = pd.DataFrame(0.0, index=genes, columns=genes)
        
        rng = np.random.default_rng(self.seed)
        for target in genes:
            predictors = [gene for gene in genes if gene != target and gene in allowed]
            if not predictors:
                continue
            X = self.gene_expression[predictors].to_numpy(dtype=float)
            y = self.gene_expression[target].to_numpy(dtype=float)
            plot_this_target = target == self.plot_target
            scores = self.build_forest(
                X, y, rng=rng,
                feature_names=predictors if plot_this_target else None,
                target=target if plot_this_target else None,
            )
            weights.loc[predictors, target] = scores
        return weights

    def build_forest(
        self, X, y, *, rng=None, feature_names=None, target=None,
    ) -> np.ndarray:
        """Average per-gene raw SSE reductions over bootstrap regression trees."""
        X, y = np.asarray(X, dtype=float), np.asarray(y, dtype=float)
        if X.ndim != 2 or y.ndim != 1 or len(X) != len(y):
            raise ValueError("X must be N x M and y must be a length-N vector.")
        if len(y) < 2 or X.shape[1] < 1:
            raise ValueError("Need at least two samples and one predictor.")
        if not np.isfinite(X).all() or not np.isfinite(y).all():
            raise ValueError("X and y must contain only finite values.")
        n_features = X.shape[1]
        if self.K == "sqrt":
            max_features = max(1, int(np.sqrt(n_features)))
        elif self.K == "all":
            max_features = n_features
        else:
            max_features = self.K
            if max_features > n_features:
                raise ValueError("K exceeds the number of predictor columns.")

        rng = np.random.default_rng(self.seed) if rng is None else rng
        seeds = rng.integers(0, 2**31 - 1, size=(self.n_trees, 2))

        def fit_one_tree(tree_number, bootstrap_seed, tree_seed):
            # Reuse the Bootstrap class; the same indices select X and y.
            sampler = Bootstrap(seed=int(bootstrap_seed))
            indices = sampler.get_random_indices(len(y))
            tree = DecisionTreeRegressor(
                criterion="squared_error", splitter="best",
                max_features=max_features, max_depth=None,
                min_samples_split=2, min_samples_leaf=1, ccp_alpha=0.0,
                random_state=int(tree_seed),
            )
            tree.fit(X[indices], y[indices])
            plotted_tree = tree if tree_number == 0 and target is not None else None
            return self._tree_weight(tree, n_features), plotted_tree

        results = Parallel(
            n_jobs=self.nthread, prefer="threads", return_as="generator",
        )(
            delayed(fit_one_tree)(tree_number, *pair)
            for tree_number, pair in enumerate(seeds)
        )
        weight = np.zeros(n_features)
        for scores, plotted_tree in results:
            weight += scores
            if plotted_tree is not None:
                self._save_tree_plot(plotted_tree, feature_names, target)
        return weight / self.n_trees


    def _save_tree_plot(self, tree, feature_names, target) -> None:
        """Save the first fitted tree for plot_target; no node-growth animation."""
        

        self.plot_dir.mkdir(parents=True, exist_ok=True)
        fig = Figure(figsize=(20, 10))
        FigureCanvasAgg(fig)
        ax = fig.subplots()
        plot_tree(
            tree, feature_names=feature_names, filled=True, rounded=True,
            node_ids=True, max_depth=self.plot_max_depth, precision=3, ax=ax,
        )
        ax.set_title(f"First bootstrap tree predicting {target}")
        fig.tight_layout()
        # A fixed filename avoids unsafe path characters in gene names.
        fig.savefig(self.plot_dir / "first_tree.png", dpi=180)
        fig.clear()

    @staticmethod
    def _tree_weight(tree, n_features: int) -> np.ndarray:
        structure = tree.tree_
        counts = structure.weighted_n_node_samples
        impurity = structure.impurity  # Target variance for squared_error.
        weight = np.zeros(n_features)
        for node in range(structure.node_count):
            left, right = structure.children_left[node], structure.children_right[node]
            if left == -1:
                continue
            gain = (counts[node] * impurity[node]
                    - counts[left] * impurity[left]
                    - counts[right] * impurity[right])
            weight[structure.feature[node]] += max(0.0, gain)
        return weight


# Original class names remain available; constructors use keyword arguments.
Prepare_sample = PrepareSample
Bootstrp = Bootstrap
get_regulatory_network = RegulatoryNetwork

def _parse_k(value: str) -> str | int:
    """Accept a feature-selection rule or a positive integer from the CLI."""

    if value in {"sqrt", "all"}:
        return value
    try:
        count = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "K must be 'sqrt', 'all', or a positive integer."
        ) from error
    if count < 1:
        raise argparse.ArgumentTypeError("K must be positive.")
    return count


def _parse_separator(value: str) -> str:
    if value in {"tab", r"\t"}:
        return "\t"
    if value == "comma":
        return ","
    if len(value) != 1:
        raise argparse.ArgumentTypeError(
            "Use 'tab', 'comma', or a single delimiter character."
        )
    return value


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Infer GENIE3-style regulatory weights using bootstrap regression "
            "trees. Input must have a header and row names in its first column. "
            "The program removes constant genes and scales genes to unit variance; "
            "Appropriate expression normalization should be applied beforehand."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("-i", "--input", type=Path, required=True,
                        help="Expression matrix file.")
    parser.add_argument("-o", "--output", type=Path, required=True,
                        help="Output TSV matrix: regulator rows, target columns.")
    parser.add_argument("--sep", type=_parse_separator, default="\t",
                        help="Input delimiter: tab, comma, or one character.")
    parser.add_argument("--genes-are-rows", action="store_true",
                        help="Transpose input; default input has samples as rows.")
    parser.add_argument("--genes", nargs="+", default=None,
                        help="Optional gene names defining the network subset.")
    regulators = parser.add_mutually_exclusive_group()
    regulators.add_argument("--regulators", nargs="+", default=None,
                            help="Predictor gene names, or 'all'.")
    regulators.add_argument("--regulators-file", type=Path,
                            help="Text file containing one regulator gene per line.")
    parser.add_argument("--n-trees", type=int, default=1000,
                        help="Number of trees for each target gene.")
    parser.add_argument("--tree-method", choices=["RF"], default="RF",
                        help="Tree ensemble method; only RF is implemented.")
    parser.add_argument("--K", "--k", dest="K", type=_parse_k, default="sqrt",
                        help="Candidate features per node: sqrt, all, or an integer.")
    parser.add_argument("--nthread", "--threads", dest="nthread", type=int, default=1,
                        help="Parallel workers; -1 uses all available CPUs.")
    parser.add_argument("--seed", type=int, default=42,
                        help="Nonnegative random seed.")
    parser.add_argument("--no-progress", action="store_true",
                        help="Disable tree-training progress reporting.")
    parser.add_argument("--plot-target", default=None,
                        help="Save the first fitted tree for this target gene.")
    parser.add_argument("--plot-dir", type=Path, default=Path("tree_plots"),
                        help="Directory for first_tree.png, if plotting is enabled.")
    parser.add_argument("--plot-max-depth", type=int, default=3,
                        help="Displayed tree depth; does not limit training depth.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_argument_parser()
    args = parser.parse_args(argv)
    try:
        if args.input.resolve() == args.output.resolve():
            raise ValueError("Input and output must be different files.")
        if args.regulators_file is not None:
            regulators = [line.strip() for line in
                          args.regulators_file.read_text().splitlines()
                          if line.strip()]
        elif args.regulators is None or args.regulators == ["all"]:
            regulators = "all"
        else:
            regulators = args.regulators

        prepared = PrepareSample(
            gene_expr_matrix=args.input,
            genes_are_rows=args.genes_are_rows,
            sep=args.sep,
        ).prepare_matrix()
        model = RegulatoryNetwork(
            gene_expression=prepared, genes=args.genes,
            n_trees=args.n_trees, regulators=regulators,
            tree_method=args.tree_method, K=args.K,
            nthread=args.nthread, seed=args.seed,
            show_progress=not args.no_progress,
            plot_target=args.plot_target, plot_dir=args.plot_dir,
            plot_max_depth=args.plot_max_depth,
        )
        weights = model.genie3_algorithm()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        weights.to_csv(args.output, sep="\t")
    except (OSError, ValueError, ImportError) as error:
        parser.error(str(error))
    print(f"Saved regulatory weights: {args.output}")
    if args.plot_target is not None:
        print(f"Saved tree plot: {args.plot_dir / 'first_tree.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

