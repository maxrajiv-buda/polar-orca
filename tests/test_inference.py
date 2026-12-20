import contextlib, io, json, sys, types, unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import polar_orca as polar

class Polar(unittest.TestCase):
    def test_completion_device_template_and_answer_only(self):
        model, tokenizer, batch, result = [MagicMock() for _ in range(4)]
        class Batch(dict):
            def to(self, device):
                self.device=device
                return self
        batch=Batch(input_ids=types.SimpleNamespace(shape=(1,5)))
        tokenizer.return_value=batch
        model.get_input_embeddings.return_value.weight.device="fixture-device"
        model.generate.return_value=result
        tokenizer.decode.return_value="  answer  "
        self.assertEqual(polar.complete(model,tokenizer,"question",6), "answer")
        self.assertEqual(batch.device,"fixture-device")
        self.assertFalse(tokenizer.call_args.kwargs["add_special_tokens"])
        self.assertEqual(result.__getitem__.call_args.args[0],(0,slice(5,None,None)))
        self.assertFalse(model.generate.call_args.kwargs["do_sample"])
        self.assertEqual(model.generate.call_args.kwargs["max_new_tokens"],6)
        with self.assertRaisesRegex(ValueError,"shorten"):
            polar.complete(model,tokenizer,"question",2044)
        model.generate.assert_called_once()
    def test_cli_rejects_invalid_inputs_before_model_import(self):
        for args in [["--prompt","  "],["--max-new-tokens","0"],["--local-model","not-a-model"],
                     ["--prompt-file","/no/fixture"],["--prompt","x","--prompt-file","z"]]:
            with self.subTest(args=args), self.assertRaises(SystemExit) as error, contextlib.redirect_stderr(io.StringIO()):
                polar.main(args)
            self.assertEqual(error.exception.code,2)
    def test_models_and_prompt_file_with_fake_runtime(self):
        fast=MagicMock(); fast.from_pretrained.return_value=(MagicMock(), MagicMock())
        with patch.dict(sys.modules,{"unsloth":types.SimpleNamespace(FastLanguageModel=fast)}), patch.object(Path,"is_dir",return_value=True), patch.object(Path,"read_text",return_value=" question "), patch.object(polar,"complete",return_value="answer") as complete, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(polar.main(["--local-model","fixture","--prompt-file","prompt.txt"]),0)
        self.assertEqual(fast.from_pretrained.call_args.kwargs["model_name"],"fixture")
        self.assertEqual(complete.call_args.args[2],"question")
        self.assertEqual(output.getvalue(),"answer\n")

if __name__ == "__main__":
    unittest.main(verbosity=2)
