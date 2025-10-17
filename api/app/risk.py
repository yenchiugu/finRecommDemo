from pydantic import BaseModel

class RiskAnswer(BaseModel):
    """風險問卷答案（5個維度，各 0-4 分）"""
    investing_horizon: int  # 投資期限（0=<1y, 4=>10y）
    loss_tolerance: int     # 損失容忍度（0=不能接受, 4=逢低加碼）
    income_stability: int   # 收入穩定度（0=波動大, 4=非常穩定）
    knowledge_level: int    # 知識水平（0=很少, 4=穩定實踐）
    goal_urgency: int       # 目標急迫度（0=很急, 4=不急）

class RiskProfile(BaseModel):
    """風險檔案"""
    score: int              # 風險分數（0-100）
    band: str               # 風險帶（conservative/balanced/growth/aggressive）
    target_vol: tuple       # 目標波動區間

def _score_to_band(score: int) -> RiskProfile:
    """將分數轉換為風險帶"""
    if score <= 25:
        return RiskProfile(score=score, band="conservative", target_vol=(0.0, 0.08))
    if score <= 50:
        return RiskProfile(score=score, band="balanced", target_vol=(0.08, 0.12))
    if score <= 75:
        return RiskProfile(score=score, band="growth", target_vol=(0.12, 0.18))
    return RiskProfile(score=score, band="aggressive", target_vol=(0.18, 1.0))

def calc_score(ans: RiskAnswer) -> RiskProfile:
    """計算風險分數

    公式：horizon*6 + loss*8 + income*4 + knowledge*5 + (4-urgency)*5
    總分範圍：0-100
    """
    s = (ans.investing_horizon * 6 +
         ans.loss_tolerance * 8 +
         ans.income_stability * 4 +
         ans.knowledge_level * 5 +
         (4 - ans.goal_urgency) * 5)

    # 限制在 0-100 範圍
    s = max(0, min(100, int(s)))

    return _score_to_band(s)
