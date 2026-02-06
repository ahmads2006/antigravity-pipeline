# Contributing to KCD2 Arabic Translation Pipeline

Thank you for your interest in contributing! This document provides guidelines for contributing to the project.

## 🤝 How to Contribute

### Reporting Bugs

1. **Check existing issues** to avoid duplicates
2. **Use the bug report template** when creating new issues
3. **Include**:
   - Clear description of the problem
   - Steps to reproduce
   - Expected vs actual behavior
   - System information (OS, Python version, GPU)
   - Relevant log files or screenshots

### Suggesting Features

1. **Open a discussion** first to gauge interest
2. **Explain the use case** - why is this feature needed?
3. **Describe the proposed solution** - how should it work?
4. **Consider alternatives** - are there other approaches?

### Pull Requests

1. **Fork the repository** and create a feature branch
2. **Follow the code style** (see below)
3. **Add tests** for new functionality
4. **Update documentation** as needed
5. **Ensure all tests pass** before submitting
6. **Write clear commit messages**

## 🏗️ Development Setup

```powershell
# Clone your fork
git clone https://github.com/YOUR_USERNAME/kcd2-arabic-translation.git
cd kcd2-arabic-translation

# Create virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r auto_pipeline/requirements.txt
pip install -r hybrid_api/requirements.txt

# Install development dependencies
pip install pytest black flake8 mypy
```

## 📝 Code Style

### Python Style Guide

- **Follow PEP 8** with these exceptions:
  - Line length: 100 characters (not 79)
  - Use double quotes for strings

- **Use type hints** for function signatures:
  ```python
  def translate_batch(texts: List[str]) -> List[str]:
      ...
  ```

- **Document functions** with docstrings:
  ```python
  def validate_filesystem() -> Tuple[bool, str]:
      """
      Validate file system safety and permissions.
      
      Returns:
          (success, message) - True if valid, error message if not
      """
  ```

### Safety-First Principles

All code must follow these safety principles:

1. **Fail Loudly**: Never swallow exceptions silently
   ```python
   # ❌ Bad
   try:
       risky_operation()
   except:
       pass
   
   # ✅ Good
   try:
       risky_operation()
   except Exception as e:
       logger.error(f"Operation failed: {e}")
       raise
   ```

2. **Atomic Operations**: Use SafeIO for file writes
   ```python
   # ❌ Bad
   with open(file, 'w') as f:
       json.dump(data, f)
   
   # ✅ Good
   with SafeIO.safe_open(file, 'w') as f:
       json.dump(data, f)
   ```

3. **Validate Inputs**: Check preconditions
   ```python
   def process_file(path: str):
       if not os.path.exists(path):
           raise FileNotFoundError(f"File not found: {path}")
       # ... proceed
   ```

4. **Return Status**: Functions should return (success, message)
   ```python
   def validate_something() -> Tuple[bool, str]:
       if not condition:
           return False, "Validation failed: reason"
       return True, "Validation passed"
   ```

## 🧪 Testing

### Running Tests

```powershell
# Run all tests
cd auto_pipeline
python -m pytest

# Run specific test
python test_startup_orchestrator.py

# Run with coverage
python -m pytest --cov=. --cov-report=html
```

### Writing Tests

- **Test safety guarantees**: Ensure no silent failures
- **Test failure paths**: Not just happy paths
- **Use descriptive names**: `test_startup_fails_when_api_unhealthy`
- **Mock external dependencies**: GPU, API calls, file system

Example:

```python
def test_orchestrator_fails_loudly_on_missing_directory():
    """Ensure orchestrator returns clear error when input dir missing."""
    # Setup: Remove input directory
    shutil.rmtree("input")
    
    # Execute
    success, msg = orchestrator.start_system()
    
    # Assert
    assert success is False
    assert "Input directory not found" in msg
```

## 📚 Documentation

### Code Comments

- **Explain WHY, not WHAT**: Code shows what, comments explain why
- **Document safety contracts**: Explain failure modes
- **Mark critical sections**: Use `# CRITICAL:` for important logic

### README Updates

When adding features:
- Update root README.md
- Update folder-specific READMEs
- Add examples to documentation
- Update architecture diagrams if needed

## 🔒 Security

### Sensitive Data

- **Never commit secrets**: API keys, tokens, credentials
- **Use .env files**: For local configuration
- **Add to .gitignore**: Any files containing secrets
- **Review before commit**: Check for accidental secret exposure

### Reporting Vulnerabilities

- **Do NOT open public issues** for security vulnerabilities
- **Email maintainers** privately with details
- **Allow time for fix** before public disclosure

## 🎯 Areas Needing Help

We especially welcome contributions in:

- **Linux/Mac Support**: Testing and compatibility fixes
- **Performance Optimization**: Parallel processing, caching improvements
- **Test Coverage**: More comprehensive test suites
- **Documentation**: Tutorials, examples, translations
- **UI Improvements**: Dashboard enhancements, themes

## ✅ Pull Request Checklist

Before submitting, ensure:

- [ ] Code follows style guide
- [ ] All tests pass
- [ ] New tests added for new features
- [ ] Documentation updated
- [ ] No secrets committed
- [ ] Commit messages are clear
- [ ] PR description explains changes
- [ ] Safety principles followed

## 📞 Contact


- **Email**: [hrobahmad9@gmail.com]

## 🙏 Thank You!

Every contribution, no matter how small, is valued and appreciated. Thank you for helping make this project better!
