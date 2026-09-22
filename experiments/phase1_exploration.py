import matplotlib.pyplot as plt

def plot_squat_posture(points, cop_x, foot_range):
    plt.figure(figsize=(6, 8))
    # Segments
    plt.plot([points['heel'].x, points['toe'].x], [0, 0], 'k-', lw=4, label='Pied')
    plt.plot([points['ankle'].x, points['knee'].x], [points['ankle'].y, points['knee'].y], 'b-o', lw=3, label='Tibia')
    plt.plot([points['knee'].x, points['hip'].x], [points['knee'].y, points['hip'].y], 'r-o', lw=3, label='Fémur')
    plt.plot([points['hip'].x, points['shoulder'].x], [points['hip'].y, points['shoulder'].y], 'g-o', lw=3, label='Tronc')
    
    # Barre et CoP
    plt.plot(points['barbell'].x, points['barbell'].y, 'ko', markersize=14, label='Barre')
    plt.axvline(cop_x, color='m', linestyle='--', label='CoP')
    
    plt.xlim(-0.4, 0.6)
    plt.ylim(-0.1, 1.9)
    plt.gca().set_aspect('equal')
    plt.title("Posture Sagittale 2D Optimisée")
    plt.legend()
    plt.grid(True)
    plt.show()