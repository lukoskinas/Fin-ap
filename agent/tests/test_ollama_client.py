from unittest.mock import patch, MagicMock
import pytest

from agent.ollama_client import OllamaClient, OllamaError


class TestChat:
    def test_returns_parsed_json(self):
        mock_response = {"message": {"content": '{"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]}'}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.chat.return_value = mock_response
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            result = client.chat("test prompt")
            assert result == {"trades": [{"side": "BUY", "symbol": "AAPL", "quantity": 5}]}

    def test_returns_raw_on_invalid_json(self):
        mock_response = {"message": {"content": "not valid json"}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.chat.return_value = mock_response
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            with pytest.raises(OllamaError, match="Invalid JSON"):
                client.chat("test prompt")

    def test_raises_on_ollama_error(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.chat.side_effect = Exception("connection refused")
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            with pytest.raises(OllamaError, match="connection refused"):
                client.chat("test prompt")

    def test_passes_correct_params(self):
        mock_response = {"message": {"content": '{"trades": []}'}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_chat = MockClient.return_value.chat
            mock_chat.return_value = mock_response
            client = OllamaClient(model="llama3.1:8b", base_url="http://myhost:11434", temperature=0.5, timeout=60)
            client.chat("my prompt")
            MockClient.assert_called_once_with(host="http://myhost:11434", timeout=60)
            mock_chat.assert_called_once_with(
                model="llama3.1:8b",
                messages=[{"role": "user", "content": "my prompt"}],
                format="json",
                options={"temperature": 0.5, "num_ctx": 8192},
            )

    def test_passes_system_and_user_messages(self):
        mock_response = {"message": {"content": '{"trades": []}'}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_chat = MockClient.return_value.chat
            mock_chat.return_value = mock_response
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            client.chat("user prompt", system="system prompt")
            mock_chat.assert_called_once_with(
                model="mistral-nemo:latest",
                messages=[
                    {"role": "system", "content": "system prompt"},
                    {"role": "user", "content": "user prompt"},
                ],
                format="json",
                options={"temperature": 0.3, "num_ctx": 8192},
            )

    def test_omits_system_message_when_none(self):
        mock_response = {"message": {"content": '{"trades": []}'}}
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_chat = MockClient.return_value.chat
            mock_chat.return_value = mock_response
            client = OllamaClient(model="mistral-nemo:latest", temperature=0.3, timeout=120)
            client.chat("user prompt")
            mock_chat.assert_called_once_with(
                model="mistral-nemo:latest",
                messages=[{"role": "user", "content": "user prompt"}],
                format="json",
                options={"temperature": 0.3, "num_ctx": 8192},
            )


class TestVerifyConnection:
    def test_succeeds_with_exact_match(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_model = MagicMock()
            mock_model.model = "mistral-nemo:latest"
            MockClient.return_value.list.return_value = MagicMock(models=[mock_model])
            client = OllamaClient(model="mistral-nemo:latest")
            assert client.verify_connection() is True

    def test_succeeds_with_base_name_match(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_model = MagicMock()
            mock_model.model = "mistral-nemo:latest"
            MockClient.return_value.list.return_value = MagicMock(models=[mock_model])
            client = OllamaClient(model="mistral-nemo:7b")
            assert client.verify_connection() is True

    def test_raises_when_model_not_found(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            mock_model = MagicMock()
            mock_model.model = "llama3.1:8b"
            MockClient.return_value.list.return_value = MagicMock(models=[mock_model])
            client = OllamaClient(model="mistral-nemo:latest")
            with pytest.raises(OllamaError, match="not found"):
                client.verify_connection()

    def test_raises_on_connection_failure(self):
        with patch("agent.ollama_client.ollama.Client") as MockClient:
            MockClient.return_value.list.side_effect = Exception("connection refused")
            client = OllamaClient(model="mistral-nemo:latest")
            with pytest.raises(OllamaError, match="Cannot connect"):
                client.verify_connection()
