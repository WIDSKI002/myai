import os
from typing import List, Dict

class AirLLMBackend:
    """Prosty adapter AirLLM. Model inicjalizuje się leniwie przy pierwszym zapytaniu."""
    def __init__(self):
        self.model_id = os.getenv("MYAI_MODEL", "Qwen/Qwen2.5-7B-Instruct")
        self.max_new_tokens = int(os.getenv("MYAI_MAX_NEW_TOKENS", "512"))
        self._model = None
        self._tokenizer = None

    def load(self):
        if self._model is not None:
            return
        from airllm import AutoModel
        from transformers import AutoTokenizer
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model_id, trust_remote_code=True
        )
        # AirLLM API zgodna z AutoModel; kompatybilność zależy od modelu i wersji.
        self._model = AutoModel.from_pretrained(self.model_id)

    def generate(self, messages: List[Dict[str, str]], memories: str, summary: str) -> str:
        self.load()
        system = (
            "Jesteś MyAI, prywatnym, pomocnym asystentem. Odpowiadasz po polsku, "
            "chyba że użytkownik poprosi inaczej. Nie zmyślaj wspomnień. "
            "Jeśli kontekst pamięci nie zawiera odpowiedzi, powiedz to uczciwie.\n\n"
            f"STRESZCZENIE DOTYCHCZASOWEJ ROZMOWY:\n{summary or '(brak)'}\n\n"
            f"ODNALEZIONE WSPOMNIENIA:\n{memories or '(brak)'}"
        )
        chat = [{"role": "system", "content": system}] + messages[-12:]
        if hasattr(self._tokenizer, "apply_chat_template"):
            prompt = self._tokenizer.apply_chat_template(
                chat, tokenize=False, add_generation_prompt=True
            )
        else:
            prompt = "\n".join(f"{m['role']}: {m['content']}" for m in chat) + "\nassistant:"
        inputs = self._tokenizer(
            [prompt], return_tensors="pt", truncation=True, max_length=4096
        )
        # AirLLM w typowym użyciu przyjmuje input_ids.
        output = self._model.generate(
            inputs["input_ids"], max_new_tokens=self.max_new_tokens,
            do_sample=True, temperature=0.7, top_p=0.9
        )
        new_tokens = output[0][inputs["input_ids"].shape[1]:]
        return self._tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
