"""Rodada 28p (do PR #1 do Codex): a rede de perigo recusa entrada inválida em vez de treinar calada."""
import numpy as np
import pytest

from src.machine_learning.neural_net import NeuralNetwork


def test_rejects_non_binary_labels():
    with pytest.raises(ValueError, match="rótulos binários"):
        NeuralNetwork([2, 4, 1]).fit(np.ones((4, 2)), np.array([0, 1, 2, 0]), epochs=1)


def test_rejects_unknown_optimizer():
    with pytest.raises(ValueError, match="optimizer"):
        NeuralNetwork([2, 4, 1]).fit(np.ones((4, 2)), np.array([0, 1, 0, 1]), optimizer="rmsprop", epochs=1)


def test_rejects_length_mismatch():
    with pytest.raises(ValueError, match="linhas"):
        NeuralNetwork([2, 4, 1]).fit(np.ones((4, 2)), np.array([0, 1, 0]), epochs=1)


def test_gradient_check_with_l2_two_hidden_layers():
    rng = np.random.default_rng(7)
    X = rng.normal(size=(12, 3))
    y = rng.integers(0, 2, size=12).astype(float)
    net = NeuralNetwork([3, 5, 3, 1], learning_rate=0.003, l2=0.07, seed=19)
    assert net.gradient_check(X, y, eps=1e-5, n_checks=80, seed=5)["max_relative_error"] < 1e-4
    assert net.n_parameters() == (3 * 5 + 5) + (5 * 3 + 3) + (3 + 1)
