# Security Policy

## 🔒 Reporting a Vulnerability

If you discover a security vulnerability, please **DO NOT** open a public issue.

Instead, please report it privately by:

1. **Email**: [Maintainer email - to be added]
2. **GitHub Security Advisory**: Use the "Security" tab to report privately

We will respond within 48 hours and work with you to address the issue.

## 🛡️ Security Guarantees

This project is designed with security and safety in mind:

### Data Safety

- **No Data Exfiltration**: All processing happens locally
- **No External Calls**: Unless explicitly configured (ENABLE_API_FALLBACK=true)
- **Atomic Writes**: Progress files use SafeIO to prevent corruption
- **No Silent Failures**: All errors are logged and reported

### File System Safety

- **Read-Only Input**: Input files are never modified
- **Isolated Output**: Output files written to dedicated directories
- **Lock Handling**: SafeIO prevents concurrent write conflicts
- **Permission Checks**: Validates file system permissions before starting

### Process Safety

- **Subprocess Isolation**: API server runs in separate process
- **Graceful Shutdown**: All processes terminated cleanly on exit
- **Resource Limits**: GPU temp monitoring, memory checks
- **Timeout Enforcement**: Watchdog prevents infinite hangs

## 🚨 Known Security Considerations

### Local API Server (HTTP)

The API server runs on `http://127.0.0.1:8000` by default.

**Security Note**: This is HTTP, not HTTPS. Data is not encrypted.

**Mitigation**: 
- Server binds to localhost only (not accessible externally)
- No sensitive data transmitted (only translation text)
- For production use, configure HTTPS if needed

### External API Fallback (Optional)

If `ENABLE_API_FALLBACK=true`, the system may call external APIs.

**Security Note**: Translation text sent to external services.

**Mitigation**:
- Disabled by default
- Requires explicit configuration
- User controls which API is used
- No API keys stored in code (use .env)

### Model Files

Translation models downloaded from Hugging Face.

**Security Note**: Models are large binary files (~600MB).

**Mitigation**:
- Downloaded from official Hugging Face repository
- Verify model source before use
- Models cached locally after first download

## 🔐 Best Practices

### For Users

1. **Keep .env private**: Never commit .env to version control
2. **Review external APIs**: If using fallback, verify API provider
3. **Monitor logs**: Check logs for unexpected behavior
4. **Update dependencies**: Keep Python packages up to date

### For Contributors

1. **No secrets in code**: Use environment variables
2. **Validate inputs**: Check all user-provided data
3. **Fail safely**: Errors should not expose sensitive info
4. **Review dependencies**: Check for known vulnerabilities

## 📊 Dependency Security

We use:
- `transformers` - Official Hugging Face library
- `torch` - Official PyTorch
- `fastapi` - Well-maintained web framework
- `rich` - Terminal UI library

All dependencies are pinned in `requirements.txt` for reproducibility.

To check for vulnerabilities:

```powershell
pip install safety
safety check -r auto_pipeline/requirements.txt
```

## 🔄 Security Updates

We will:
- Monitor dependency vulnerabilities
- Release patches promptly
- Announce security updates in release notes
- Credit reporters (with permission)

## ✅ Secure Configuration Checklist

- [ ] `.env` file created and not committed
- [ ] `ENABLE_API_FALLBACK` set appropriately
- [ ] External API keys (if used) stored in .env
- [ ] Logs directory has appropriate permissions
- [ ] Output directory isolated from system files

## 📞 Contact

For security-related questions:
- **Email**: [hrobahmad9@gmail.com]
---

**Thank you for helping keep this project secure!**
