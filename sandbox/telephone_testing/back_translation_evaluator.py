"""
Back Translation Evaluation Pipeline

This module implements a comprehensive system for evaluating translation quality using
back-translation methodology. It translates text to a target language, then translates
it back to English, and compares the result against the original text using multiple
similarity metrics.

Components:
    - TranslationService: Abstract base for translation API integrations
    - Multiple service implementations: Google, Azure, DeepL, ChatGPT
    - SimilarityEvaluator: Three comparison methods (Levenshtein, sequence, semantic)
    - BackTranslationPipeline: Orchestrates the evaluation workflow
    - File I/O: Load gold standards, export results to JSON/CSV

Usage:
    pipeline = BackTranslationPipeline(services)
    results = pipeline.evaluate_batch(gold_standards, "es", [("google", "deepl")])
    pipeline.save_results_csv("results.csv")
"""

import json
import csv
import os
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass, asdict
from datetime import datetime
from abc import ABC, abstractmethod
from difflib import SequenceMatcher
import re


# ============================================================================
# TRANSLATION SERVICE IMPLEMENTATIONS
# ============================================================================

class TranslationService(ABC):
    """
    Abstract base class for translation service implementations.
    
    All translation services must inherit from this class and implement
    the translate() method to integrate with the pipeline.
    """
    
    @abstractmethod
    def translate(self, text: str, target_lang: str, source_lang: str = "en") -> str:
        """
        Translate text from source language to target language.
        
        Args:
            text: Text to translate
            target_lang: Target language code (e.g., 'es', 'fr', 'de')
            source_lang: Source language code (default: 'en')
        
        Returns:
            Translated text
        
        Raises:
            NotImplementedError: If service is not configured
            Exception: If API call fails
        """
        pass


class GoogleTranslateService(TranslationService):
    """
    Google Translate API integration.
    
    Requires: google-cloud-translate library and valid API key
    Setup: pip install google-cloud-translate
    
    Configuration:
        1. Set up Google Cloud project with Translate API enabled
        2. Create service account and download JSON key
        3. Set GOOGLE_APPLICATION_CREDENTIALS environment variable
    """
    
    def __init__(self, api_key: str = None):
        """
        Initialize Google Translate service.
        
        Args:
            api_key: Optional API key (uses environment variable if not provided)
        """
        self.api_key = api_key
        # Uncomment when configured:
        # from google.cloud import translate_v2
        # self.client = translate_v2.Client(...)
    
    def translate(self, text: str, target_lang: str, source_lang: str = "en") -> str:
        """Translate text using Google Translate API."""
        raise NotImplementedError(
            "Configure Google Translate:\n"
            "1. Install: pip install google-cloud-translate\n"
            "2. Set GOOGLE_APPLICATION_CREDENTIALS environment variable\n"
            "3. Uncomment client initialization in __init__"
        )


class AzureTranslatorService(TranslationService):
    """
    Azure Translator API integration.
    
    Requires: azure-cognitiveservices-language-translator library
    Setup: pip install azure-cognitiveservices-language-translator
    
    Configuration:
        1. Create Azure Translator resource
        2. Obtain API key and endpoint from Azure portal
        3. Pass to constructor
    """
    
    def __init__(self, api_key: str, endpoint: str):
        """
        Initialize Azure Translator service.
        
        Args:
            api_key: Azure API key
            endpoint: Azure endpoint URL
        """
        self.api_key = api_key
        self.endpoint = endpoint
        # Uncomment when configured:
        # self.client = TextTranslationClient(...)
    
    def translate(self, text: str, target_lang: str, source_lang: str = "en") -> str:
        """Translate text using Azure Translator API."""
        raise NotImplementedError(
            "Configure Azure Translator:\n"
            "1. Install: pip install azure-cognitiveservices-language-translator\n"
            "2. Set api_key and endpoint from Azure portal\n"
            "3. Uncomment client initialization in __init__"
        )


class DeepLService(TranslationService):
    """
    DeepL API integration.
    
    Requires: deepl library
    Setup: pip install deepl
    
    Configuration:
        1. Sign up at www.deepl.com
        2. Obtain free or pro API key
        3. Pass to constructor
    
    Note: DeepL uses different language codes (e.g., 'ES' for Spanish)
    """
    
    def __init__(self, api_key: str):
        """
        Initialize DeepL service.
        
        Args:
            api_key: DeepL API authentication key
        """
        self.api_key = api_key
        # Uncomment when configured:
        # import deepl
        # self.translator = deepl.Translator(api_key)
    
    def translate(self, text: str, target_lang: str, source_lang: str = "en") -> str:
        """
        Translate text using DeepL API.
        
        Args:
            text: Text to translate
            target_lang: Target language code (e.g., 'es', 'fr')
            source_lang: Source language code (default: 'en')
        
        Returns:
            Translated text
        
        Note: DeepL requires uppercase language codes internally
        """
        raise NotImplementedError(
            "Configure DeepL:\n"
            "1. Install: pip install deepl\n"
            "2. Get free API key from www.deepl.com\n"
            "3. Uncomment translator initialization in __init__"
        )


class ChatGPTService(TranslationService):
    """
    OpenAI ChatGPT API integration for translation.
    
    Requires: openai library
    Setup: pip install openai
    
    Configuration:
        1. Create OpenAI account and generate API key
        2. Pass to constructor
        3. Ensure sufficient API quota
    
    Note: ChatGPT-based translation can be more contextual but slower/costlier
    """
    
    def __init__(self, api_key: str, model: str = "gpt-3.5-turbo"):
        """
        Initialize ChatGPT translation service.
        
        Args:
            api_key: OpenAI API key
            model: Model to use (default: gpt-3.5-turbo)
        """
        self.api_key = api_key
        self.model = model
        # Uncomment when configured:
        # import openai
        # openai.api_key = api_key
    
    def translate(self, text: str, target_lang: str, source_lang: str = "en") -> str:
        """
        Translate text using ChatGPT API.
        
        Args:
            text: Text to translate
            target_lang: Target language name or code
            source_lang: Source language (default: 'en' for English)
        
        Returns:
            Translated text
        """
        raise NotImplementedError(
            "Configure ChatGPT:\n"
            "1. Install: pip install openai\n"
            "2. Get API key from platform.openai.com\n"
            "3. Uncomment OpenAI initialization in __init__"
        )


# ============================================================================
# DATA STRUCTURES
# ============================================================================

@dataclass
class BackTranslationResult:
    """
    Represents the complete results of a back-translation evaluation.
    
    Attributes:
        original_text: The starting English text
        target_language: Target language code (e.g., 'es' for Spanish)
        forward_service: Service used for EN → target language translation
        back_service: Service used for target language → EN translation
        forward_translated: Text after forward translation
        back_translated: Text after back-translation to English
        similarity_score: Computed similarity between original and back-translated (0-1)
        similarity_method: Method used for comparison (levenshtein/sequence/semantic)
        timestamp: ISO format timestamp of evaluation
    """
    original_text: str
    target_language: str
    forward_service: str
    back_service: str
    forward_translated: str
    back_translated: str
    similarity_score: float
    similarity_method: str
    timestamp: str


# ============================================================================
# SIMILARITY EVALUATION
# ============================================================================

class SimilarityEvaluator:
    """
    Computes similarity between original and back-translated text.
    
    Provides three different similarity metrics:
    - Levenshtein: Edit distance based (character-level)
    - Sequence Matcher: Longest contiguous matching subsequence
    - Semantic: Word overlap using Jaccard similarity
    
    All methods normalize results to 0-1 range where 1.0 = identical.
    """
    
    @staticmethod
    def levenshtein_similarity(s1: str, s2: str) -> float:
        """
        Calculate similarity using normalized Levenshtein distance.
        
        Levenshtein distance counts minimum edits (insert/delete/substitute)
        needed to transform one string to another. This method normalizes
        by the length of the longer string.
        
        Pros:
            - Character-level precision
            - Good for catching small variations
        
        Cons:
            - Sensitive to punctuation and spacing
            - Can penalize slight word order changes
        
        Args:
            s1: First string
            s2: Second string
        
        Returns:
            Similarity score (0.0 = completely different, 1.0 = identical)
        """
        s1, s2 = s1.lower().strip(), s2.lower().strip()
        longer, shorter = (s1, s2) if len(s1) >= len(s2) else (s2, s1)
        if len(longer) == 0:
            return 1.0
        distance = _levenshtein_distance(longer, shorter)
        return 1.0 - (distance / len(longer))
    
    @staticmethod
    def sequence_matcher_similarity(s1: str, s2: str) -> float:
        """
        Calculate similarity using Python's SequenceMatcher.
        
        Finds longest contiguous matching subsequence and computes ratio.
        This is the default method as it balances precision with robustness.
        
        Pros:
            - Handles word order changes
            - Robust to minor variations
            - Fast implementation
        
        Cons:
            - May be less sensitive to small errors
        
        Args:
            s1: First string
            s2: Second string
        
        Returns:
            Similarity ratio (0.0 = completely different, 1.0 = identical)
        """
        s1, s2 = s1.lower().strip(), s2.lower().strip()
        return SequenceMatcher(None, s1, s2).ratio()
    
    @staticmethod
    def semantic_similarity(s1: str, s2: str) -> float:
        """
        Calculate similarity using word overlap (Jaccard similarity).
        
        Extracts words from both strings and computes intersection/union ratio.
        This is semantic-level comparison, ignoring word order and structure.
        
        Pros:
            - Robust to paraphrasing
            - Ignores word order
            - Good for content preservation
        
        Cons:
            - Ignores grammatical structure
            - May give high scores for synonymous rephrasing
        
        Args:
            s1: First string
            s2: Second string
        
        Returns:
            Jaccard similarity (0.0 = no overlap, 1.0 = identical words)
        """
        s1_words = set(re.findall(r'\b\w+\b', s1.lower()))
        s2_words = set(re.findall(r'\b\w+\b', s2.lower()))
        if not s1_words or not s2_words:
            return 1.0 if s1_words == s2_words else 0.0
        intersection = len(s1_words & s2_words)
        union = len(s1_words | s2_words)
        return intersection / union if union > 0 else 0.0


def _levenshtein_distance(s1: str, s2: str) -> int:
    """
    Compute Levenshtein distance between two strings.
    
    Uses dynamic programming to calculate minimum number of single-character
    edits (insertions, deletions, substitutions) required to change one
    string into another.
    
    Args:
        s1: First string (typically the longer one)
        s2: Second string (typically the shorter one)
    
    Returns:
        Integer distance (0 = identical, higher = more different)
    """
    if len(s1) < len(s2):
        return _levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)
    
    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    return previous_row[-1]


# ============================================================================
# MAIN PIPELINE
# ============================================================================

class BackTranslationPipeline:
    """
    Orchestrates the complete back-translation evaluation workflow.
    
    Workflow:
        1. Accept original English text
        2. Translate to target language (forward translation)
        3. Translate back to English (back translation)
        4. Compare original vs back-translated text
        5. Score and store results
    
    Supports:
        - Multiple translation services (can be different for forward/back)
        - Multiple languages
        - Batch processing
        - Three similarity metrics
        - Results export (JSON/CSV)
    
    Example:
        services = {
            "google": GoogleTranslateService(api_key),
            "deepl": DeepLService(api_key),
        }
        pipeline = BackTranslationPipeline(services)
        results = pipeline.evaluate_batch(
            gold_standards=["Hello world", "Good morning"],
            target_language="es",
            service_pairs=[("google", "deepl"), ("deepl", "google")]
        )
        pipeline.save_results_csv("results.csv")
    """
    
    def __init__(self, services: Dict[str, TranslationService]):
        """
        Initialize the back-translation pipeline.
        
        Args:
            services: Dictionary mapping service names to TranslationService instances.
                      Example: {"google": GoogleTranslateService(...), ...}
        """
        self.services = services
        self.evaluator = SimilarityEvaluator()
        self.results: List[BackTranslationResult] = []
    
    def evaluate_text(
        self,
        original_text: str,
        target_language: str,
        forward_service: str,
        back_service: str,
        similarity_method: str = "sequence_matcher"
    ) -> BackTranslationResult:
        """
        Execute single back-translation evaluation.
        
        Performs:
            1. Forward translation (EN → target language)
            2. Back translation (target language → EN)
            3. Similarity evaluation (original vs back-translated)
        
        Args:
            original_text: English text to evaluate
            target_language: Target language code (e.g., 'es', 'fr', 'de')
            forward_service: Translation service for EN → target
            back_service: Translation service for target → EN
            similarity_method: Comparison method
                - 'levenshtein': Character-level edit distance
                - 'sequence_matcher': Contiguous sequence matching (default)
                - 'semantic': Word overlap
        
        Returns:
            BackTranslationResult object containing all evaluation data
        
        Raises:
            KeyError: If requested services not in pipeline
            Exception: If translation service calls fail
        """
        # Validate services exist
        if forward_service not in self.services:
            raise KeyError(f"Forward service '{forward_service}' not configured")
        if back_service not in self.services:
            raise KeyError(f"Back service '{back_service}' not configured")
        
        # Forward translation (English to target language)
        forward_translated = self.services[forward_service].translate(
            original_text, target_language, "en"
        )
        
        # Back translation (target language to English)
        back_translated = self.services[back_service].translate(
            forward_translated, "en", target_language
        )
        
        # Calculate similarity based on specified method
        if similarity_method == "levenshtein":
            similarity = self.evaluator.levenshtein_similarity(original_text, back_translated)
        elif similarity_method == "semantic":
            similarity = self.evaluator.semantic_similarity(original_text, back_translated)
        else:  # Default to sequence_matcher
            similarity = self.evaluator.sequence_matcher_similarity(original_text, back_translated)
        
        # Create result object
        result = BackTranslationResult(
            original_text=original_text,
            target_language=target_language,
            forward_service=forward_service,
            back_service=back_service,
            forward_translated=forward_translated,
            back_translated=back_translated,
            similarity_score=similarity,
            similarity_method=similarity_method,
            timestamp=datetime.now().isoformat()
        )
        
        self.results.append(result)
        return result
    
    def evaluate_batch(
        self,
        gold_standards: List[str],
        target_language: str,
        service_pairs: List[Tuple[str, str]]
    ) -> List[BackTranslationResult]:
        """
        Evaluate multiple texts with multiple service combinations.
        
        For each gold standard text and each service pair, performs
        a complete back-translation evaluation.
        
        Args:
            gold_standards: List of English reference texts
            target_language: Target language code (e.g., 'es', 'fr')
            service_pairs: List of (forward_service, back_service) tuples.
                           Example: [("google", "deepl"), ("deepl", "google")]
        
        Returns:
            List of BackTranslationResult objects
        
        Example:
            texts = ["Hello", "Good morning", "How are you?"]
            pairs = [("google", "azure"), ("deepl", "google")]
            results = pipeline.evaluate_batch(texts, "es", pairs)
            # Creates 6 evaluations (3 texts × 2 service pairs)
        """
        results = []
        total = len(gold_standards) * len(service_pairs)
        
        for idx, text in enumerate(gold_standards):
            for forward_svc, back_svc in service_pairs:
                print(f"Evaluating {idx + 1}/{len(gold_standards)}: "
                      f"{forward_svc} → {back_svc}")
                result = self.evaluate_text(text, target_language, forward_svc, back_svc)
                results.append(result)
        
        return results
    
    def save_results_json(self, filename: str):
        """
        Export all results to JSON file.
        
        JSON format preserves all evaluation data with full precision.
        Useful for further analysis or sharing results.
        
        Args:
            filename: Output JSON file path
        
        Example:
            pipeline.save_results_json("evaluation_results.json")
        """
        with open(filename, 'w') as f:
            json.dump([asdict(r) for r in self.results], f, indent=2)
        print(f"Results saved to {filename}")
    
    def save_results_csv(self, filename: str):
        """
        Export all results to CSV file.
        
        CSV format is spreadsheet-friendly for analysis in Excel/Sheets.
        Each row represents one evaluation.
        
        Args:
            filename: Output CSV file path
        
        Example:
            pipeline.save_results_csv("evaluation_results.csv")
        """
        if not self.results:
            print("No results to export")
            return
        
        with open(filename, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=asdict(self.results[0]).keys())
            writer.writeheader()
            for result in self.results:
                writer.writerow(asdict(result))
        print(f"Results saved to {filename}")
    
    def print_summary(self):
        """
        Print summary statistics of evaluation results.
        
        Displays average similarity scores grouped by service pair.
        Useful for quickly comparing service combinations.
        
        Output format:
            Forward_Service → Back_Service: 0.8523 (n=5)
        """
        if not self.results:
            print("No results to summarize")
            return
        
        print("\n" + "="*60)
        print("BACK TRANSLATION EVALUATION SUMMARY")
        print("="*60 + "\n")
        
        avg_scores = {}
        for result in self.results:
            key = f"{result.forward_service} → {result.back_service}"
            if key not in avg_scores:
                avg_scores[key] = []
            avg_scores[key].append(result.similarity_score)
        
        for key, scores in sorted(avg_scores.items()):
            avg = sum(scores) / len(scores)
            min_score = min(scores)
            max_score = max(scores)
            print(f"{key}:")
            print(f"  Average: {avg:.4f}")
            print(f"  Min: {min_score:.4f}, Max: {max_score:.4f}")
            print(f"  Count: {len(scores)}\n")


# ============================================================================
# FILE I/O UTILITIES
# ============================================================================

def load_gold_standards(filename: Optional[str] = None) -> List[str]:
    """
    Load gold standard texts from a file.
    
    Supports multiple file formats:
    - CSV: One text per row (first column used, or first non-empty column)
    - JSON: Array of strings ["text1", "text2", ...]
    - TXT: One text per line
    
    If filename is None, prompts user for input.
    
    Args:
        filename: Path to file containing gold standards.
                  If None, user is prompted.
    
    Returns:
        List of text strings
    
    Raises:
        FileNotFoundError: If file doesn't exist
        ValueError: If file format is unsupported
    
    Example:
        texts = load_gold_standards("gold_standards.csv")
        texts = load_gold_standards()  # Prompts user for filename
    """
    if filename is None:
        filename = input("Enter path to gold standards file (CSV/JSON/TXT): ").strip()
    
    if not os.path.exists(filename):
        raise FileNotFoundError(f"File not found: {filename}")
    
    texts = []
    _, ext = os.path.splitext(filename)
    ext = ext.lower()
    
    if ext == '.csv':
        print(f"Loading CSV file: {filename}")
        with open(filename, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader, None)  # Skip header if present
            for row in reader:
                if row and any(row):  # Skip empty rows
                    texts.append(row[0].strip())
    
    elif ext == '.json':
        print(f"Loading JSON file: {filename}")
        with open(filename, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, list):
                texts = [str(item).strip() for item in data]
            else:
                raise ValueError("JSON file must contain an array of strings")
    
    elif ext == '.txt':
        print(f"Loading TXT file: {filename}")
        with open(filename, 'r', encoding='utf-8') as f:
            texts = [line.strip() for line in f if line.strip()]
    
    else:
        raise ValueError(f"Unsupported file format: {ext}. Use CSV, JSON, or TXT.")
    
    print(f"Loaded {len(texts)} gold standard texts\n")
    return texts


# ============================================================================
# EXAMPLE USAGE
# ============================================================================

if __name__ == "__main__":
    """
    Example usage of the back-translation evaluation pipeline.
    
    To use this script:
    1. Configure your translation services with API keys
    2. Create a gold standards file (CSV/JSON/TXT)
    3. Run this script and follow prompts
    """
    
    print("Back Translation Evaluation Pipeline")
    print("="*60 + "\n")
    
    # Step 1: Load gold standards
    try:
        gold_standards_file = input(
            "Enter path to gold standards file (or press Enter to be prompted): "
        ).strip()
        if not gold_standards_file:
            gold_standards_file = None
        
        gold_standards = load_gold_standards(gold_standards_file)
        
        if not gold_standards:
            print("No gold standards loaded. Exiting.")
            exit(1)
        
        print(f"First text: {gold_standards[0][:100]}...\n")
    
    except FileNotFoundError as e:
        print(f"Error: {e}")
        exit(1)
    except ValueError as e:
        print(f"Error: {e}")
        exit(1)
    
    # Step 2: Configure translation services
    # IMPORTANT: Configure your API keys before using
    services = {
        # Uncomment and configure as needed:
        # "google": GoogleTranslateService(api_key="YOUR_KEY"),
        # "azure": AzureTranslatorService(api_key="YOUR_KEY", endpoint="YOUR_ENDPOINT"),
        # "deepl": DeepLService(api_key="YOUR_KEY"),
        # "chatgpt": ChatGPTService(api_key="YOUR_KEY"),
    }
    
    if not services:
        print("\nNo translation services configured!")
        print("Please uncomment and configure services in the script.")
        exit(1)
    
    # Step 3: Initialize pipeline
    pipeline = BackTranslationPipeline(services)
    
    # Step 4: Define evaluation parameters
    target_language = input("Enter target language code (e.g., 'es', 'fr', 'de'): ").strip()
    
    service_pairs = [
        # Example: [("google", "deepl"), ("deepl", "google"), ("google", "google")]
        # Configure based on your services
    ]
    
    if not service_pairs:
        print("\nNo service pairs defined!")
        print("Please configure service_pairs in the script.")
        exit(1)
    
    # Step 5: Run evaluation
    print(f"\nEvaluating {len(gold_standards)} texts with {len(service_pairs)} service pairs")
    print(f"Total evaluations: {len(gold_standards) * len(service_pairs)}\n")
    
    # results = pipeline.evaluate_batch(gold_standards, target_language, service_pairs)
    
    # Step 6: Display and export results
    # pipeline.print_summary()
    # pipeline.save_results_json("results.json")
    # pipeline.save_results_csv("results.csv")
