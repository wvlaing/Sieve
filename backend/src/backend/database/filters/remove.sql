DELETE FROM filters WHERE applies_to = %s AND kind = %s AND lower(keyword) = lower(%s)
