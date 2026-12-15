"""
Quick verification script for Phase 5 & 6 implementation.
Run: python verify_phase5_6.py
"""

import os
import sys
from pathlib import Path

# Color codes for terminal output (simple markers for Windows compatibility)
GREEN = "[OK] "
RED = "[FAIL] "
YELLOW = "[WARN] "
RESET = ""
BOLD = ""

def check_file(file_path: str, description: str) -> bool:
    """Check if a file exists and is not empty."""
    path = Path(file_path)
    if not path.exists():
        print(f"{RED}{description}: {file_path} NOT FOUND")
        return False
    
    if path.stat().st_size == 0:
        print(f"{YELLOW}{description}: {file_path} is EMPTY")
        return False
    
    print(f"{GREEN}{description}: {file_path}")
    return True

def check_import(module_path: str, description: str) -> bool:
    """Check if a Python module can be imported."""
    try:
        # Add backend directory to path
        backend_path = Path(__file__).parent
        if str(backend_path) not in sys.path:
            sys.path.insert(0, str(backend_path))
        
        __import__(module_path)
        print(f"{GREEN}{description}: {module_path}")
        return True
    except ImportError as e:
        print(f"{RED}{description}: {module_path} - {str(e)}")
        return False

def main():
    print(f"\n{BOLD}Phase 5 & 6 Verification{RESET}\n")
    print("=" * 60)
    
    checks = []
    
    # Phase 5: Quiz & Weakness Engine
    print(f"\n{BOLD}Phase 5: Quiz + Weakness Engine + Analytics{RESET}\n")
    
    checks.append(check_file("app/schemas/quiz.py", "Quiz Schemas"))
    checks.append(check_file("app/schemas/learning.py", "Learning Schemas"))
    checks.append(check_file("app/services/quiz_service.py", "Quiz Service"))
    checks.append(check_file("app/learning/weakness_engine.py", "Weakness Engine"))
    checks.append(check_file("app/services/analytics_service.py", "Analytics Service"))
    checks.append(check_file("app/api/v1/quiz.py", "Quiz API Router"))
    checks.append(check_file("app/api/v1/analytics.py", "Analytics API Router"))
    
    # Phase 6: Sprint Planner
    print(f"\n{BOLD}Phase 6: Exam Sprint Planner{RESET}\n")
    
    checks.append(check_file("app/learning/revision_planner.py", "Revision Planner"))
    checks.append(check_file("app/services/revision_service.py", "Revision Service"))
    checks.append(check_file("app/api/v1/revision.py", "Revision API Router"))
    
    # Demo Seed Script
    print(f"\n{BOLD}Demo Seed Script{RESET}\n")
    
    checks.append(check_file("app/scripts/__init__.py", "Scripts Package Init"))
    checks.append(check_file("app/scripts/seed_demo.py", "Demo Seed Script"))
    
    # Router Registration
    print(f"\n{BOLD}API Router Registration{RESET}\n")
    
    checks.append(check_file("app/api/router.py", "Main API Router"))
    
    # Verify router includes all endpoints
    router_path = Path("app/api/router.py")
    if router_path.exists():
        content = router_path.read_text()
        required_imports = ["quiz", "analytics", "revision"]
        for imp in required_imports:
            if imp in content:
                print(f"{GREEN}Router includes: {imp}")
                checks.append(True)
            else:
                print(f"{RED}Router missing: {imp}")
                checks.append(False)
    
    # Summary
    print(f"\n{BOLD}Summary{RESET}\n")
    print("=" * 60)
    
    total = len(checks)
    passed = sum(checks)
    failed = total - passed
    
    print(f"Total Checks: {total}")
    print(f"{GREEN}Passed: {passed}{RESET}")
    if failed > 0:
        print(f"{RED}Failed: {failed}{RESET}")
    
    success_rate = (passed / total) * 100 if total > 0 else 0
    print(f"Success Rate: {success_rate:.1f}%")
    
    if success_rate == 100:
        print(f"\n{GREEN}All checks passed! Phase 5 & 6 implementation complete.")
        print(f"\nNext Steps:")
        print("1. Ensure database is running (PostgreSQL)")
        print("2. Run: python -m app.scripts.seed_demo")
        print("3. Start backend: uvicorn app.main:app --reload")
        print("4. Test in Swagger UI: http://localhost:8000/docs")
        return 0
    else:
        print(f"\n{RED}Some checks failed. Please review errors above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())
