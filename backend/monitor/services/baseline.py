def seasonal_ratio(observation):
    if observation and observation.median and observation.chlorophyll is not None:
        return observation.chlorophyll / observation.median
    return None
